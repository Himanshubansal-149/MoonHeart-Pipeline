from .base import AgentFailed, Ctx, LLMAgent, SemanticError
from .factcheck import FactcheckAgent
from .production import ProductionStage
from .research import ResearchAgent
from .script import ScriptAgent

# Agents by the state they consume, per phase. Later phases add to this.
PHASE_AGENTS = {
    1: [ResearchAgent, ScriptAgent],
    2: [FactcheckAgent, ProductionStage],
}


def agents_for_phase(phase: int) -> dict:
    reg = {}
    for p in range(1, phase + 1):
        for cls in PHASE_AGENTS.get(p, []):
            reg[cls.from_state] = cls()
    return reg


__all__ = ["AgentFailed", "Ctx", "LLMAgent", "SemanticError", "agents_for_phase"]
