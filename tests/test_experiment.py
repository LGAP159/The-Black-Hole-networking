import unittest

from black_hole_networking.benchmark import run_benchmark
from black_hole_networking.experiment import run_experiment
from black_hole_networking.models import (
    HorizonZone,
    KnowledgeState,
    Reachability,
    SimulationConfig,
)


def estimates_for(result, step):
    return {
        item["node_id"]: item
        for item in result["estimates"]
        if item["step"] == step
    }


class ExperimentTests(unittest.TestCase):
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
