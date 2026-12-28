import unittest
from unittest.mock import Mock, patch
from backend.scorecard.orchestration.cli import pace_after_success, run_experiment

class RequestPacingTests(unittest.TestCase):
    def test_pacing_before_remaining_request(self):
        db=Mock()
        db.experiment.return_value={"spent_calls":2,"max_calls":3}
        db.jobs.return_value=[{"state":"succeeded"},{"state":"pending"}]
        with patch("backend.scorecard.orchestration.cli.time.sleep") as sleep:
            pace_after_success(db,"test",65)
            sleep.assert_called_once_with(65)
    def test_no_pacing_after_completion_or_budget_exhaustion(self):
        db=Mock()
        with patch("backend.scorecard.orchestration.cli.time.sleep") as sleep:
            db.experiment.return_value={"spent_calls":3,"max_calls":3}
            db.jobs.return_value=[{"state":"pending"}]
            pace_after_success(db,"test",65)
            db.experiment.return_value={"spent_calls":2,"max_calls":3}
            db.jobs.return_value=[{"state":"succeeded"}]
            pace_after_success(db,"test",65)
            sleep.assert_not_called()
    def test_invalid_pacing_rejected_before_provider_access(self):
        for seconds in (0,601):
            with self.assertRaises(ValueError):run_experiment(Mock(),"test",True,seconds)
