#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_HANDLER_BINDINGS_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_HANDLER_BINDINGS_HPP_

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "handler/handler_config.hpp"

namespace py = pybind11;

inline void bind_handler_config(py::module& m) {
  using namespace mettagrid;

  // EntityRef enum
  py::enum_<EntityRef>(m, "EntityRef")
      .value("actor", EntityRef::actor)
      .value("target", EntityRef::target)
      .value("actor_collective", EntityRef::actor_collective)
      .value("target_collective", EntityRef::target_collective);

  // AlignmentCondition enum
  py::enum_<AlignmentCondition>(m, "AlignmentCondition")
      .value("aligned", AlignmentCondition::aligned)
      .value("unaligned", AlignmentCondition::unaligned)
      .value("same_collective", AlignmentCondition::same_collective)
      .value("different_collective", AlignmentCondition::different_collective);

  // AlignTo enum
  py::enum_<AlignTo>(m, "AlignTo").value("actor_collective", AlignTo::actor_collective).value("none", AlignTo::none);

  // HandlerType enum
  py::enum_<HandlerType>(m, "HandlerType")
      .value("on_use", HandlerType::on_use)
      .value("on_update", HandlerType::on_update)
      .value("aoe", HandlerType::aoe);

  // StatsTarget enum
  py::enum_<StatsTarget>(m, "StatsTarget")
      .value("game", StatsTarget::game)
      .value("agent", StatsTarget::agent)
      .value("collective", StatsTarget::collective);

  // Filter configs
  py::class_<VibeFilterConfig>(m, "VibeFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &VibeFilterConfig::entity)
      .def_readwrite("vibe_id", &VibeFilterConfig::vibe_id);

  py::class_<ResourceFilterConfig>(m, "ResourceFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &ResourceFilterConfig::entity)
      .def_readwrite("resource_id", &ResourceFilterConfig::resource_id)
      .def_readwrite("min_amount", &ResourceFilterConfig::min_amount);

  py::class_<AlignmentFilterConfig>(m, "AlignmentFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &AlignmentFilterConfig::entity)
      .def_readwrite("condition", &AlignmentFilterConfig::condition);

  py::class_<TagFilterConfig>(m, "TagFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &TagFilterConfig::entity)
      .def_readwrite("tag_id", &TagFilterConfig::tag_id);

  py::class_<ObjectTypeFilterConfig>(m, "ObjectTypeFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &ObjectTypeFilterConfig::entity)
      .def_readwrite("tag_id", &ObjectTypeFilterConfig::tag_id);

  py::class_<CollectiveFilterConfig>(m, "CollectiveFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &CollectiveFilterConfig::entity)
      .def_readwrite("collective_id", &CollectiveFilterConfig::collective_id);

  py::class_<NearCollectiveFilterConfig>(m, "NearCollectiveFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &NearCollectiveFilterConfig::entity)
      .def_readwrite("collective", &NearCollectiveFilterConfig::collective)
      .def_readwrite("range", &NearCollectiveFilterConfig::range);

  py::class_<NearFilterConfig>(m, "NearFilterConfig")
      .def(py::init<>())
      .def_readwrite("entity", &NearFilterConfig::entity)
      .def_readwrite("target_tag", &NearFilterConfig::target_tag)
      .def_readwrite("range", &NearFilterConfig::range)
      // Methods to add inner filters
      .def(
          "add_vibe_filter",
          [](NearFilterConfig& self, const VibeFilterConfig& cfg) { self.inner_filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_resource_filter",
          [](NearFilterConfig& self, const ResourceFilterConfig& cfg) { self.inner_filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_alignment_filter",
          [](NearFilterConfig& self, const AlignmentFilterConfig& cfg) { self.inner_filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_tag_filter",
          [](NearFilterConfig& self, const TagFilterConfig& cfg) { self.inner_filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_collective_filter",
          [](NearFilterConfig& self, const CollectiveFilterConfig& cfg) { self.inner_filters.push_back(cfg); },
          py::arg("filter"));

  // Mutation configs
  py::class_<ResourceDeltaMutationConfig>(m, "ResourceDeltaMutationConfig")
      .def(py::init<>())
      .def_readwrite("entity", &ResourceDeltaMutationConfig::entity)
      .def_readwrite("resource_id", &ResourceDeltaMutationConfig::resource_id)
      .def_readwrite("delta", &ResourceDeltaMutationConfig::delta);

  py::class_<ResourceTransferMutationConfig>(m, "ResourceTransferMutationConfig")
      .def(py::init<>())
      .def_readwrite("source", &ResourceTransferMutationConfig::source)
      .def_readwrite("destination", &ResourceTransferMutationConfig::destination)
      .def_readwrite("resource_id", &ResourceTransferMutationConfig::resource_id)
      .def_readwrite("amount", &ResourceTransferMutationConfig::amount);

  py::class_<AlignmentMutationConfig>(m, "AlignmentMutationConfig")
      .def(py::init<>())
      .def_readwrite("align_to", &AlignmentMutationConfig::align_to);

  py::class_<FreezeMutationConfig>(m, "FreezeMutationConfig")
      .def(py::init<>())
      .def_readwrite("duration", &FreezeMutationConfig::duration);

  py::class_<ClearInventoryMutationConfig>(m, "ClearInventoryMutationConfig")
      .def(py::init<>())
      .def_readwrite("entity", &ClearInventoryMutationConfig::entity)
      .def_readwrite("resource_ids", &ClearInventoryMutationConfig::resource_ids);

  py::class_<AttackMutationConfig>(m, "AttackMutationConfig")
      .def(py::init<>())
      .def_readwrite("weapon_resource", &AttackMutationConfig::weapon_resource)
      .def_readwrite("armor_resource", &AttackMutationConfig::armor_resource)
      .def_readwrite("health_resource", &AttackMutationConfig::health_resource)
      .def_readwrite("damage_multiplier", &AttackMutationConfig::damage_multiplier);

  py::class_<AlignToCollectiveMutationConfig>(m, "AlignToCollectiveMutationConfig")
      .def(py::init<>())
      .def_readwrite("collective_name", &AlignToCollectiveMutationConfig::collective_name)
      .def_readwrite("collective_tag_id", &AlignToCollectiveMutationConfig::collective_tag_id);

  py::class_<StatsMutationConfig>(m, "StatsMutationConfig")
      .def(py::init<>())
      .def_readwrite("stat_name", &StatsMutationConfig::stat_name)
      .def_readwrite("delta", &StatsMutationConfig::delta)
      .def_readwrite("target", &StatsMutationConfig::target);

  py::class_<AddTagMutationConfig>(m, "AddTagMutationConfig")
      .def(py::init<>())
      .def_readwrite("entity", &AddTagMutationConfig::entity)
      .def_readwrite("tag_id", &AddTagMutationConfig::tag_id);

  py::class_<RemoveTagMutationConfig>(m, "RemoveTagMutationConfig")
      .def(py::init<>())
      .def_readwrite("entity", &RemoveTagMutationConfig::entity)
      .def_readwrite("tag_id", &RemoveTagMutationConfig::tag_id);

  // HandlerConfig with methods to add filters and mutations
  py::class_<HandlerConfig, std::shared_ptr<HandlerConfig>>(m, "HandlerConfig")
      .def(py::init<>())
      .def(py::init<const std::string&>(), py::arg("name"))
      .def_readwrite("name", &HandlerConfig::name)
      .def_readwrite("range", &HandlerConfig::range)
      // Add filter methods - each type wraps into the variant
      .def(
          "add_vibe_filter",
          [](HandlerConfig& self, const VibeFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_resource_filter",
          [](HandlerConfig& self, const ResourceFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_alignment_filter",
          [](HandlerConfig& self, const AlignmentFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_tag_filter",
          [](HandlerConfig& self, const TagFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_near_filter",
          [](HandlerConfig& self, const NearFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      // Add mutation methods - each type wraps into the variant
      .def(
          "add_resource_delta_mutation",
          [](HandlerConfig& self, const ResourceDeltaMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_resource_transfer_mutation",
          [](HandlerConfig& self, const ResourceTransferMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_alignment_mutation",
          [](HandlerConfig& self, const AlignmentMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_freeze_mutation",
          [](HandlerConfig& self, const FreezeMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_clear_inventory_mutation",
          [](HandlerConfig& self, const ClearInventoryMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_attack_mutation",
          [](HandlerConfig& self, const AttackMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_align_to_collective_mutation",
          [](HandlerConfig& self, const AlignToCollectiveMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_stats_mutation",
          [](HandlerConfig& self, const StatsMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_add_tag_mutation",
          [](HandlerConfig& self, const AddTagMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_remove_tag_mutation",
          [](HandlerConfig& self, const RemoveTagMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"));

  // AOEConfig with methods to add filters and mutations
  py::class_<AOEConfig, std::shared_ptr<AOEConfig>>(m, "AOEConfig")
      .def(py::init<>())
      .def_readwrite("target_tag", &AOEConfig::target_tag)
      .def_readwrite("range", &AOEConfig::range)
      .def_readwrite("mobile", &AOEConfig::mobile)
      .def_readwrite("effect_self", &AOEConfig::effect_self)
      // Add filter methods - each type wraps into the variant
      .def(
          "add_vibe_filter",
          [](AOEConfig& self, const VibeFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_resource_filter",
          [](AOEConfig& self, const ResourceFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_alignment_filter",
          [](AOEConfig& self, const AlignmentFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_tag_filter",
          [](AOEConfig& self, const TagFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_near_filter",
          [](AOEConfig& self, const NearFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      // Add mutation methods - each type wraps into the variant
      .def(
          "add_resource_delta_mutation",
          [](AOEConfig& self, const ResourceDeltaMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_resource_transfer_mutation",
          [](AOEConfig& self, const ResourceTransferMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_alignment_mutation",
          [](AOEConfig& self, const AlignmentMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_freeze_mutation",
          [](AOEConfig& self, const FreezeMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_clear_inventory_mutation",
          [](AOEConfig& self, const ClearInventoryMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_attack_mutation",
          [](AOEConfig& self, const AttackMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_align_to_collective_mutation",
          [](AOEConfig& self, const AlignToCollectiveMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_stats_mutation",
          [](AOEConfig& self, const StatsMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"));

  // EventConfig with methods to add filters and mutations
  py::class_<EventConfig, std::shared_ptr<EventConfig>>(m, "EventConfig")
      .def(py::init<>())
      .def(py::init<const std::string&>(), py::arg("name"))
      .def_readwrite("name", &EventConfig::name)
      .def_readwrite("target_tag", &EventConfig::target_tag)
      .def_readwrite("timesteps", &EventConfig::timesteps)
      .def_readwrite("max_targets", &EventConfig::max_targets)
      // Add filter methods - each type wraps into the variant
      .def(
          "add_vibe_filter",
          [](EventConfig& self, const VibeFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_resource_filter",
          [](EventConfig& self, const ResourceFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_alignment_filter",
          [](EventConfig& self, const AlignmentFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_tag_filter",
          [](EventConfig& self, const TagFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_object_type_filter",
          [](EventConfig& self, const ObjectTypeFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_collective_filter",
          [](EventConfig& self, const CollectiveFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      .def(
          "add_near_collective_filter",
          [](EventConfig& self, const NearCollectiveFilterConfig& cfg) { self.filters.push_back(cfg); },
          py::arg("filter"))
      // Add mutation methods - each type wraps into the variant
      .def(
          "add_resource_delta_mutation",
          [](EventConfig& self, const ResourceDeltaMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_resource_transfer_mutation",
          [](EventConfig& self, const ResourceTransferMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_alignment_mutation",
          [](EventConfig& self, const AlignmentMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_freeze_mutation",
          [](EventConfig& self, const FreezeMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_clear_inventory_mutation",
          [](EventConfig& self, const ClearInventoryMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_attack_mutation",
          [](EventConfig& self, const AttackMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_align_to_collective_mutation",
          [](EventConfig& self, const AlignToCollectiveMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_stats_mutation",
          [](EventConfig& self, const StatsMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_add_tag_mutation",
          [](EventConfig& self, const AddTagMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"))
      .def(
          "add_remove_tag_mutation",
          [](EventConfig& self, const RemoveTagMutationConfig& cfg) { self.mutations.push_back(cfg); },
          py::arg("mutation"));
}

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_HANDLER_BINDINGS_HPP_
