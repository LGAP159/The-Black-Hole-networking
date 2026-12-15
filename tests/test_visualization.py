import unittest

from black_hole_networking.experiment import run_experiment
from black_hole_networking.models import SimulationConfig
from black_hole_networking.visualization_trace import build_visualization_trace


class VisualizationTraceTests(unittest.TestCase):
    def test_trace_projection_keeps_replay_states_separate_and_stable(self):
        experiment = run_experiment(
            SimulationConfig(
                node_count=6,
                agent_count=2,
                steps=4,
                packet_loss=0.0,
                core_link_loss=0.0,
                max_delay_steps=0,
            )
        )
        trace = build_visualization_trace(experiment)

        self.assertEqual(trace["schema_version"], "1.0.0")
        self.assertEqual(len(trace["steps"]), 4)
        self.assertTrue(trace["ground_truth_included"])
        self.assertEqual(len(trace["topology"]["nodes"]), 6)
        self.assertEqual(
            sum(node["role"] == "core" for node in trace["topology"]["nodes"]),
            1,
        )
        frame = trace["steps"][0]
        self.assertLessEqual(
            {node["hoc_zone"] for node in frame["nodes"]},
            {"inside", "frontier", "outside"},
        )
        self.assertTrue(all("ground_truth" in node for node in frame["nodes"]))
        self.assertTrue(all(link["state"] == "unknown" for link in frame["links"]))
        self.assertTrue(all(link["ground_truth_state"] in {"up", "down"} for link in frame["links"]))
        self.assertIn("used_evidence_ids", frame["nodes"][0]["justification"])
        self.assertIn("perception_delay_steps", frame["hoc_metrics"])
        self.assertTrue(all("observed_step" in event for event in frame["probes_and_observations"]))

    def test_trace_repeats_byte_stable_when_serialized(self):
        import json

        config = SimulationConfig(node_count=6, agent_count=2, steps=3, seed=22)
        first = build_visualization_trace(run_experiment(config))
        second = build_visualization_trace(run_experiment(config))
        self.assertEqual(
            json.dumps(first, sort_keys=True, separators=(",", ":")),
            json.dumps(second, sort_keys=True, separators=(",", ":")),
        )


if __name__ == "__main__":
    unittest.main()
