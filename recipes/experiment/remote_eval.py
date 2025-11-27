import json
from typing import Sequence

from pydantic import Field

from metta.common.tool.tool import ToolResult, ToolWithResult
from metta.sim.runner import SimulationRunConfig
from metta.tools.eval import EvaluateTool, normalize_policy_to_uri
from metta.tools.utils.auto_config import auto_replay_dir


class ExecuteRemoteEvalTool(ToolWithResult):
    simulations: Sequence[SimulationRunConfig]
    policy_version_id: str
    replay_dir: str = Field(default_factory=auto_replay_dir)
    result_file_path: str

    group: str | None = None
    stats_server_uri: str | None = None
    write_to_wandb: bool = True

    def run_job(self) -> ToolResult:
        if self.stats_server_uri is None:
            raise ValueError("stats_server_uri is required")

        policy_uri = normalize_policy_to_uri(self.policy_version_id)
        eval_tool = EvaluateTool(
            simulations=self.simulations,
            policy_uris=policy_uri,
            replay_dir=self.replay_dir,
            group=self.group,
            stats_server_uri=self.stats_server_uri,
            write_to_wandb=self.write_to_wandb,
        )
        try:
            eval_tool.invoke({})
            return ToolResult(result="success")
        except Exception as e:
            return ToolResult(result="failure", error=str(e))


def eval(
    policy_version_id: str,
    task_data_path: str,
    result_file_path: str,
) -> ExecuteRemoteEvalTool:
    with open(task_data_path, "rb") as f:
        simulations_json = f.read()
    sim_json_array = json.loads(simulations_json)["simulations"]
    simulations = [SimulationRunConfig.model_validate(sim) for sim in sim_json_array]

    return ExecuteRemoteEvalTool(
        simulations=simulations,
        policy_version_id=policy_version_id,
        result_file_path=result_file_path,
    )
