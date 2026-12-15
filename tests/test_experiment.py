import unittest
import tempfile
from pathlib import Path

from black_hole_networking.benchmark import run_benchmark
from black_hole_networking.clock import SimulationClock
from black_hole_networking.diagnosis import diagnose_step
from black_hole_networking.estimation import estimate_node
from black_hole_networking.experiment import run_experiment
from black_hole_networking.inference import hmm_probability_unavailable
from black_hole_networking.models import (
    HorizonZone,
    KnowledgeState,
    Node,
    Observation,
    Reachability,
    SimulationConfig,
)
from black_hole_networking.observability_study import run_observability_study, write_study_artifacts
from black_hole_networking.redteam import run_prior_shift_study
from black_hole_networking.topology import active_link_ids, build_topology, reachable_from_core


def estimates_for(result, step):
    return {
        item["node_id"]: item
        for item in result["estimates"]
        if item["step"] == step
    }


class ExperimentTests(unittest.TestCase):
    def test_agents_in_one_failure_domain_do_not_supply_two_misses(self):
        config = SimulationConfig(
            node_count=6,
            steps=3,
            packet_loss=0.0,
            minimum_independent_agents=2,
        )
        node = Node("node-000", "region-00")
        evidence = [
            Observation("o1", node.node_id, "agent-00", 1, 1, False, ()),
            Observation("o2", node.node_id, "agent-01", 1, 1, False, ()),
        ]
        estimate = estimate_node(
            node,
            1,
            evidence,
            [],
            config,
            {"agent-00": "shared", "agent-01": "shared"},
        )
        self.assertEqual(estimate.knowledge, KnowledgeState.UNKNOWN)

    def test_late_observation_is_used_by_diagnosis_when_received(self):
        config = SimulationConfig(node_count=6, agent_count=3, steps=4)
        topology = build_topology(config)
        action = {
            "selected_step": 0,
            "agent_id": "agent-00",
            "node_id": "node-000",
            "planned_path": [],
        }
        late_result = Observation("late", "node-000", "agent-00", 0, 2, True, ())
        without_arrival = diagnose_step(2, [], [], [action], topology, {}, config)
        with_arrival = diagnose_step(2, [late_result], [], [action], topology, {}, config)
        prior = next(
            row["posterior"] for row in without_arrival["top_hypotheses"]
            if row["scope"] == "node" and row["target"] == "node-000"
        )
        posterior = next(
            (row["posterior"] for row in with_arrival["top_hypotheses"]
             if row["scope"] == "node" and row["target"] == "node-000"),
            0.0,
        )
        self.assertLess(posterior, prior)

        expired_result = Observation("expired", "node-000", "agent-00", 0, 8, False, ())
        after_expiry = diagnose_step(8, [expired_result], [], [action], topology, {}, config)
        no_current_evidence = diagnose_step(8, [], [], [action], topology, {}, config)
        self.assertEqual(after_expiry["top_hypotheses"], no_current_evidence["top_hypotheses"])

    def test_prior_shift_study_reports_calibration_and_abstention(self):
        result = run_prior_shift_study(
            SimulationConfig(node_count=6, agent_count=3, steps=4, core_link_loss=0.0),
            assumed_priors=[0.02, 0.5],
            seed_count=2,
        )
        self.assertEqual(len(result["raw_runs"]), 4)
        self.assertIn("ece_10_bins", result["aggregates"][0]["metrics"])
        self.assertIn("abstention_risk", result["aggregates"][0]["metrics"])

    def test_simulation_clock_advances_only_in_integer_steps(self):
        clock = SimulationClock()
        self.assertEqual(clock.now, 0)
        self.assertEqual(clock.after(3), 3)
        self.assertEqual(clock.advance(), 1)

    def test_ring_redundancy_survives_a_single_backbone_link_failure(self):
        chain = SimulationConfig(
            node_count=9,
            scenario="link-outage",
            topology_family="regional-chain",
            fault_start=0,
            fault_duration=1,
        )
        ring = SimulationConfig(
            node_count=9,
            scenario="link-outage",
            topology_family="regional-ring",
            fault_start=0,
            fault_duration=1,
        )
        chain_topology = build_topology(chain)
        ring_topology = build_topology(ring)
        self.assertNotIn("node-000", reachable_from_core(
            chain_topology, active_link_ids(chain, chain_topology, 0)
        ))
        self.assertIn("node-000", reachable_from_core(
            ring_topology, active_link_ids(ring, ring_topology, 0)
        ))

    def test_observer_coupling_controls_the_number_of_failure_domains(self):
        independent = build_topology(SimulationConfig(node_count=9, agent_count=6, observer_coupling=0.0))
        coupled = build_topology(SimulationConfig(node_count=9, agent_count=6, observer_coupling=1.0))
        self.assertEqual(len({agent.failure_domain for agent in independent.agents}), 6)
        self.assertEqual(len({agent.failure_domain for agent in coupled.agents}), 1)

    def test_dependency_aware_policy_avoids_duplicate_domain_target_probes(self):
        config = SimulationConfig(
            node_count=6,
            agent_count=6,
            observer_coupling=1.0,
            steps=1,
            strategy="adaptive-dependency",
            probe_budget_per_step=6,
        )
        result = run_experiment(config)
        domain_by_agent = {
            agent["agent_id"]: agent["failure_domain"]
            for agent in result["topology"]["observer_agents"]
        }
        pairs = [
            (domain_by_agent[action["agent_id"]], action["node_id"])
            for action in result["probe_schedule"]
        ]
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_temporal_hmm_uses_late_observations_at_their_original_step(self):
        config = SimulationConfig(
            node_count=6,
            estimator_mode="hmm-temporal",
            packet_loss=0.0,
            hmm_recovery_probability=0.2,
        )
        node = Node("node-000", "region-00")
        late_healthy = Observation("late-ok", node.node_id, "agent-00", 0, 2, True, ())
        probability = hmm_probability_unavailable(
            node, 2, [late_healthy], config, {"agent-00": "domain-0"}
        )
        self.assertLess(probability, config.prior_unavailable)

    def test_redteam_scenarios_expose_intermitence_and_simultaneous_faults(self):
        intermittent = run_experiment(SimulationConfig(
            node_count=6,
            steps=7,
            scenario="intermittent-node-outage",
            fault_start=2,
            fault_duration=4,
            core_link_loss=0.0,
        ))
        states = [
            intermittent["ground_truth"][step]["nodes"]["node-000"]["service_available"]
            for step in range(2, 6)
        ]
        self.assertEqual(states, [False, True, False, True])

        simultaneous = run_experiment(SimulationConfig(
            node_count=9,
            steps=4,
            scenario="multi-fault",
            fault_start=1,
            fault_duration=2,
            core_link_loss=0.0,
        ))
        truth = simultaneous["ground_truth"][1]
        self.assertFalse(truth["nodes"]["node-000"]["service_available"])
        self.assertFalse(truth["agents"]["agent-00"]["agent_available"])
        self.assertFalse(truth["links"]["backbone:region-00:region-01"])
        self.assertIsNone(
            simultaneous["summary"]["evaluation"]["diagnosis_top1_accuracy_during_injected_fault"]
        )

    def test_strict_invariants_and_provenance_are_emitted(self):
        config = SimulationConfig(
            seed=12,
            node_count=6,
            agent_count=3,
            steps=4,
            core_link_loss=0.0,
            strict_invariants=True,
        )
        result = run_experiment(config)

        self.assertEqual(result["provenance"]["seed"], config.seed)
        self.assertEqual(len(result["provenance"]["config_hash"]), 64)
        self.assertEqual(len(result["provenance"]["result_hash"]), 64)
        self.assertIn("brier_score", result["summary"]["evaluation"]["probabilistic_quality"])
        self.assertIn("risk_when_not_abstaining", result["summary"]["evaluation"]["abstention"])
        self.assertIn("service_availability_detection", result["summary"]["evaluation"])
        self.assertIn("perception_delay_steps", result["horizon_metrics"][-1]["hoc"])

    def test_strict_cost_budget_is_respected(self):
        result = run_experiment(SimulationConfig(
            node_count=6,
            agent_count=3,
            steps=5,
            probe_budget_per_step=4,
            probe_cost_budget_per_step=2.0,
            strict_invariants=True,
        ))
        for step in range(5):
            cost = sum(
                action["cost"] for action in result["probe_schedule"]
                if action["selected_step"] == step
            )
            self.assertLessEqual(cost, 2.0)

    def test_e13_pairs_strategies_over_the_same_seeds(self):
        result = run_observability_study(
            SimulationConfig(node_count=6, agent_count=3, steps=4, core_link_loss=0.0),
            budgets=[2],
            packet_losses=[0.0],
            core_link_losses=[0.0],
            delays=[0],
            topology_families=["regional-chain", "regional-ring"],
            node_counts=[6],
            observer_couplings=[0.0, 1.0],
            estimator_modes=["bayes-independent", "hmm-temporal"],
            seed_count=2,
        )

        self.assertEqual(len(result["raw_runs"]), 48)
        self.assertEqual(result["raw_runs"][0]["seed"], result["raw_runs"][1]["seed"])
        self.assertEqual(len(result["aggregates"]), 8)
        self.assertIn("periodic", result["aggregates"][0]["strategies"])
        self.assertIn("adaptive", result["aggregates"][0]["strategies"])
        self.assertIn("adaptive-dependency", result["aggregates"][0]["strategies"])
        self.assertTrue(result["paired_differences"])
        paired = result["paired_differences"][0]["adaptive_minus_periodic"]["brier_score"]
        self.assertIn("paired_permutation_p_two_sided", paired)
        self.assertIn("p_holm_adjusted", paired)
        self.assertTrue(result["empirical_knee_heuristics"])
        with tempfile.TemporaryDirectory() as temp_dir:
            artifacts = write_study_artifacts(result, Path(temp_dir) / "e13.json")
            self.assertTrue((Path(temp_dir) / artifacts["configuration"]).exists())
            self.assertTrue((Path(temp_dir) / artifacts["raw_results"]).exists())
            self.assertTrue((Path(temp_dir) / artifacts["aggregate_report"]).exists())

    def test_fixed_seed_reproduces_the_trace_and_metrics(self):
        config = SimulationConfig(
            seed=43,
            node_count=6,
            agent_count=3,
            steps=8,
            packet_loss=0.2,
            core_link_loss=0.0,
            max_delay_steps=1,
        )
        first = run_experiment(config)
        second = run_experiment(config)

        self.assertEqual(first["observations"], second["observations"])
        self.assertEqual(first["estimates"], second["estimates"])
        self.assertEqual(first["horizon_metrics"], second["horizon_metrics"])
        self.assertEqual(
            first["provenance"]["result_hash"],
            second["provenance"]["result_hash"],
        )

    def test_independent_misses_infer_single_node_unavailable(self):
        config = SimulationConfig(
            seed=1,
            node_count=6,
            agent_count=3,
            steps=5,
            packet_loss=0.0,
            core_link_loss=0.0,
            max_delay_steps=0,
            scenario="node-outage",
            fault_start=2,
            fault_duration=2,
        )
        result = run_experiment(config)
        target = estimates_for(result, 3)["node-000"]

        self.assertEqual(target["knowledge"], KnowledgeState.INFERRED.value)
        self.assertEqual(target["reachability"], Reachability.UNAVAILABLE.value)
        self.assertGreaterEqual(target["probability_unavailable"], config.inference_threshold)

    def test_regional_observation_gap_stays_unknown(self):
        config = SimulationConfig(
            seed=2,
            node_count=9,
            agent_count=3,
            steps=6,
            packet_loss=0.0,
            core_link_loss=0.0,
            max_delay_steps=0,
            scenario="region-partition",
            fault_start=2,
            fault_duration=2,
        )
        result = run_experiment(config)
        regional = estimates_for(result, 2)
        region_zero_nodes = [
            node["node_id"]
            for node in result["topology"]["nodes"]
            if node["region"] == "region-00"
        ]

        self.assertTrue(
            all(regional[node_id]["knowledge"] == KnowledgeState.UNKNOWN.value for node_id in region_zero_nodes)
        )
        self.assertTrue(
            any(
                event["kind"] == "regional_observability_gap"
                and event["region"] == "region-00"
                for event in result["correlated_event_candidates"]
            )
        )

    def test_no_evidence_is_outside_hoc_but_not_declared_absent(self):
        config = SimulationConfig(
            seed=3,
            node_count=3,
            agent_count=2,
            steps=2,
            packet_loss=0.0,
            core_link_loss=1.0,
            max_delay_steps=0,
        )
        result = run_experiment(config)
        final = estimates_for(result, 1)

        self.assertTrue(all(item["knowledge"] == KnowledgeState.UNKNOWN.value for item in final.values()))
        self.assertTrue(all(item["horizon_zone"] == HorizonZone.OUTSIDE.value for item in final.values()))
        self.assertIn("não significa dispositivo inexistente", result["horizon_metrics"][-1]["zones"]["outside_semantics"])

    def test_link_partition_is_ranked_as_a_link_hypothesis(self):
        config = SimulationConfig(
            seed=2,
            node_count=9,
            agent_count=3,
            steps=7,
            packet_loss=0.0,
            core_link_loss=0.0,
            max_delay_steps=0,
            scenario="link-outage",
            fault_start=2,
            fault_duration=3,
        )
        result = run_experiment(config)
        top = result["diagnoses"][2]["top_hypotheses"][0]

        self.assertEqual(top["scope"], "link")
        self.assertEqual(top["target"], "backbone:region-00:region-01")
        self.assertAlmostEqual(top["posterior"], 1.0)

    def test_adaptive_policy_obeys_the_probe_budget(self):
        config = SimulationConfig(
            seed=9,
            node_count=6,
            agent_count=3,
            steps=5,
            packet_loss=0.1,
            core_link_loss=0.0,
            max_delay_steps=0,
            strategy="adaptive",
            probe_budget_per_step=4,
        )
        result = run_experiment(config)

        self.assertEqual(len(result["probe_schedule"]), config.steps * 4)
        self.assertTrue(all(action["strategy"] == "adaptive" for action in result["probe_schedule"]))
        self.assertEqual(result["summary"]["probe_budget_per_step"], 4)

    def test_benchmark_pairs_strategies_by_seed_and_budget(self):
        config = SimulationConfig(
            seed=20,
            node_count=6,
            agent_count=3,
            steps=5,
            packet_loss=0.1,
            core_link_loss=0.0,
            max_delay_steps=0,
            probe_budget_per_step=4,
        )
        result = run_benchmark(config, seed_count=2)

        self.assertEqual(result["benchmark_config"]["seeds"], [20, 21])
        self.assertEqual(len(result["runs"]["periodic"]), 2)
        self.assertEqual(len(result["runs"]["adaptive"]), 2)
        self.assertIn("f1", result["paired_differences"])

    def test_agent_outage_preserves_ambiguity_with_uplink_failure(self):
        config = SimulationConfig(
            seed=4,
            node_count=9,
            agent_count=3,
            steps=10,
            packet_loss=0.0,
            core_link_loss=0.0,
            max_delay_steps=0,
            scenario="agent-outage",
            fault_start=2,
            fault_duration=6,
        )
        result = run_experiment(config)

        self.assertGreaterEqual(
            result["summary"]["evaluation"]["diagnosis_top3_accuracy_during_injected_fault"],
            result["summary"]["evaluation"]["diagnosis_top1_accuracy_during_injected_fault"],
        )
        self.assertIn("mean_posterior_on_injected_hypothesis", result["summary"]["evaluation"])


if __name__ == "__main__":
    unittest.main()
