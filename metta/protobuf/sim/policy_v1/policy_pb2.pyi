from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class AgentObservations(_message.Message):
    __slots__ = ("agent_id", "observations")
    class Format(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        AGENT_OBSERVATIONS_FORMAT_UNKNOWN: _ClassVar[AgentObservations.Format]
        TRIPLET_V1: _ClassVar[AgentObservations.Format]
    AGENT_OBSERVATIONS_FORMAT_UNKNOWN: AgentObservations.Format
    TRIPLET_V1: AgentObservations.Format
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    OBSERVATIONS_FIELD_NUMBER: _ClassVar[int]
    agent_id: int
    observations: bytes
    def __init__(self, agent_id: _Optional[int] = ..., observations: _Optional[bytes] = ...) -> None: ...

class BatchStepRequest(_message.Message):
    __slots__ = ("episode_id", "step_id", "agent_observations")
    EPISODE_ID_FIELD_NUMBER: _ClassVar[int]
    STEP_ID_FIELD_NUMBER: _ClassVar[int]
    AGENT_OBSERVATIONS_FIELD_NUMBER: _ClassVar[int]
    episode_id: str
    step_id: int
    agent_observations: _containers.RepeatedCompositeFieldContainer[AgentObservations]
    def __init__(self, episode_id: _Optional[str] = ..., step_id: _Optional[int] = ..., agent_observations: _Optional[_Iterable[_Union[AgentObservations, _Mapping]]] = ...) -> None: ...

class AgentActions(_message.Message):
    __slots__ = ("agent_id", "action_id")
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    ACTION_ID_FIELD_NUMBER: _ClassVar[int]
    agent_id: int
    action_id: _containers.RepeatedScalarFieldContainer[int]
    def __init__(self, agent_id: _Optional[int] = ..., action_id: _Optional[_Iterable[int]] = ...) -> None: ...

class BatchStepResponse(_message.Message):
    __slots__ = ("agent_actions",)
    AGENT_ACTIONS_FIELD_NUMBER: _ClassVar[int]
    agent_actions: _containers.RepeatedCompositeFieldContainer[AgentActions]
    def __init__(self, agent_actions: _Optional[_Iterable[_Union[AgentActions, _Mapping]]] = ...) -> None: ...

class GameRules(_message.Message):
    __slots__ = ("features", "actions", "num_agents", "obs_width", "obs_height", "tags", "observation_shape", "assembler_protocols")
    class Feature(_message.Message):
        __slots__ = ("id", "name", "normalization")
        ID_FIELD_NUMBER: _ClassVar[int]
        NAME_FIELD_NUMBER: _ClassVar[int]
        NORMALIZATION_FIELD_NUMBER: _ClassVar[int]
        id: int
        name: str
        normalization: float
        def __init__(self, id: _Optional[int] = ..., name: _Optional[str] = ..., normalization: _Optional[float] = ...) -> None: ...
    class Action(_message.Message):
        __slots__ = ("id", "name")
        ID_FIELD_NUMBER: _ClassVar[int]
        NAME_FIELD_NUMBER: _ClassVar[int]
        id: int
        name: str
        def __init__(self, id: _Optional[int] = ..., name: _Optional[str] = ...) -> None: ...
    class ResourceAmount(_message.Message):
        __slots__ = ("resource", "amount")
        RESOURCE_FIELD_NUMBER: _ClassVar[int]
        AMOUNT_FIELD_NUMBER: _ClassVar[int]
        resource: str
        amount: int
        def __init__(self, resource: _Optional[str] = ..., amount: _Optional[int] = ...) -> None: ...
    class AssemblerProtocol(_message.Message):
        __slots__ = ("input_resources", "output_resources", "min_agents", "vibes", "cooldown")
        INPUT_RESOURCES_FIELD_NUMBER: _ClassVar[int]
        OUTPUT_RESOURCES_FIELD_NUMBER: _ClassVar[int]
        MIN_AGENTS_FIELD_NUMBER: _ClassVar[int]
        VIBES_FIELD_NUMBER: _ClassVar[int]
        COOLDOWN_FIELD_NUMBER: _ClassVar[int]
        input_resources: _containers.RepeatedCompositeFieldContainer[GameRules.ResourceAmount]
        output_resources: _containers.RepeatedCompositeFieldContainer[GameRules.ResourceAmount]
        min_agents: int
        vibes: _containers.RepeatedScalarFieldContainer[str]
        cooldown: int
        def __init__(self, input_resources: _Optional[_Iterable[_Union[GameRules.ResourceAmount, _Mapping]]] = ..., output_resources: _Optional[_Iterable[_Union[GameRules.ResourceAmount, _Mapping]]] = ..., min_agents: _Optional[int] = ..., vibes: _Optional[_Iterable[str]] = ..., cooldown: _Optional[int] = ...) -> None: ...
    FEATURES_FIELD_NUMBER: _ClassVar[int]
    ACTIONS_FIELD_NUMBER: _ClassVar[int]
    NUM_AGENTS_FIELD_NUMBER: _ClassVar[int]
    OBS_WIDTH_FIELD_NUMBER: _ClassVar[int]
    OBS_HEIGHT_FIELD_NUMBER: _ClassVar[int]
    TAGS_FIELD_NUMBER: _ClassVar[int]
    OBSERVATION_SHAPE_FIELD_NUMBER: _ClassVar[int]
    ASSEMBLER_PROTOCOLS_FIELD_NUMBER: _ClassVar[int]
    features: _containers.RepeatedCompositeFieldContainer[GameRules.Feature]
    actions: _containers.RepeatedCompositeFieldContainer[GameRules.Action]
    num_agents: int
    obs_width: int
    obs_height: int
    tags: _containers.RepeatedScalarFieldContainer[str]
    observation_shape: _containers.RepeatedScalarFieldContainer[int]
    assembler_protocols: _containers.RepeatedCompositeFieldContainer[GameRules.AssemblerProtocol]
    def __init__(self, features: _Optional[_Iterable[_Union[GameRules.Feature, _Mapping]]] = ..., actions: _Optional[_Iterable[_Union[GameRules.Action, _Mapping]]] = ..., num_agents: _Optional[int] = ..., obs_width: _Optional[int] = ..., obs_height: _Optional[int] = ..., tags: _Optional[_Iterable[str]] = ..., observation_shape: _Optional[_Iterable[int]] = ..., assembler_protocols: _Optional[_Iterable[_Union[GameRules.AssemblerProtocol, _Mapping]]] = ...) -> None: ...

class PreparePolicyRequest(_message.Message):
    __slots__ = ("episode_id", "game_rules", "agent_ids", "observations_format")
    EPISODE_ID_FIELD_NUMBER: _ClassVar[int]
    GAME_RULES_FIELD_NUMBER: _ClassVar[int]
    AGENT_IDS_FIELD_NUMBER: _ClassVar[int]
    OBSERVATIONS_FORMAT_FIELD_NUMBER: _ClassVar[int]
    episode_id: str
    game_rules: GameRules
    agent_ids: _containers.RepeatedScalarFieldContainer[int]
    observations_format: AgentObservations.Format
    def __init__(self, episode_id: _Optional[str] = ..., game_rules: _Optional[_Union[GameRules, _Mapping]] = ..., agent_ids: _Optional[_Iterable[int]] = ..., observations_format: _Optional[_Union[AgentObservations.Format, str]] = ...) -> None: ...

class PreparePolicyResponse(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...
