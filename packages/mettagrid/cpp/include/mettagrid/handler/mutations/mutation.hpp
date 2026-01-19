#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_MUTATIONS_MUTATION_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_MUTATIONS_MUTATION_HPP_

#include <algorithm>
#include <cmath>

#include "handler/handler_config.hpp"
#include "handler/handler_context.hpp"
#include "objects/agent.hpp"
#include "objects/collective.hpp"
#include "objects/has_inventory.hpp"

namespace mettagrid {

/**
 * Base interface for handler mutations.
 * Mutations modify state when a handler triggers.
 */
class Mutation {
public:
  virtual ~Mutation() = default;

  // Apply the mutation to the context
  virtual void apply(HandlerContext& ctx) = 0;
};

// ============================================================================
// Mutation Implementations
// ============================================================================

/**
 * ResourceDeltaMutation: Add/remove resources from an entity
 */
class ResourceDeltaMutation : public Mutation {
public:
  explicit ResourceDeltaMutation(const ResourceDeltaMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    HasInventory* entity = ctx.resolve(_config.entity);
    if (entity == nullptr) {
      return;
    }

    entity->inventory.update(_config.resource_id, _config.delta);
  }

private:
  ResourceDeltaMutationConfig _config;
};

/**
 * ResourceTransferMutation: Move resources between entities
 */
class ResourceTransferMutation : public Mutation {
public:
  explicit ResourceTransferMutation(const ResourceTransferMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    HasInventory* source = ctx.resolve(_config.source);
    HasInventory* dest = ctx.resolve(_config.destination);

    if (source == nullptr || dest == nullptr) {
      return;
    }

    InventoryDelta amount = _config.amount;
    if (amount < 0) {
      // Transfer all available
      amount = static_cast<InventoryDelta>(source->inventory.amount(_config.resource_id));
    }

    HasInventory::transfer_resources(source->inventory,
                                     dest->inventory,
                                     _config.resource_id,
                                     amount,
                                     false  // Don't destroy untransferred resources
    );
  }

private:
  ResourceTransferMutationConfig _config;
};

/**
 * AlignmentMutation: Change target's collective alignment
 */
class AlignmentMutation : public Mutation {
public:
  explicit AlignmentMutation(const AlignmentMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    // All GridObjects are Alignable - try to cast target to GridObject
    GridObject* target_obj = dynamic_cast<GridObject*>(ctx.target);
    if (target_obj == nullptr) {
      return;
    }

    switch (_config.align_to) {
      case AlignTo::actor_collective: {
        Collective* actor_coll = ctx.actor_collective();
        if (actor_coll != nullptr) {
          target_obj->setCollective(actor_coll);
        }
        break;
      }
      case AlignTo::none:
        target_obj->clearCollective();
        break;
    }
  }

private:
  AlignmentMutationConfig _config;
};

/**
 * AlignToCollectiveMutation: Align target to a specific collective by name
 * Unlike AlignmentMutation (which aligns to actor's collective), this allows
 * direct alignment to any named collective - useful for events that don't have an actor.
 * Note: Requires integration with collective registry for name->pointer lookup.
 */
class AlignToCollectiveMutation : public Mutation {
public:
  explicit AlignToCollectiveMutation(const AlignToCollectiveMutationConfig& config) : _config(config) {}

  // Set the resolved collective pointer (called during handler setup)
  void set_collective(Collective* coll) {
    _resolved_collective = coll;
  }

  void apply(HandlerContext& ctx) override {
    // Get target as GridObject
    GridObject* target_obj = dynamic_cast<GridObject*>(ctx.target);
    if (target_obj == nullptr) {
      return;
    }

    // Align to the resolved collective
    if (_resolved_collective != nullptr) {
      target_obj->setCollective(_resolved_collective);

      // Add collective tag to object's tag_ids so TagFilter can find it
      if (_config.collective_tag_id >= 0) {
        // Check if tag already exists before adding
        auto& tags = target_obj->tag_ids;
        if (std::find(tags.begin(), tags.end(), _config.collective_tag_id) == tags.end()) {
          tags.push_back(_config.collective_tag_id);
        }
      }
    }
  }

private:
  AlignToCollectiveMutationConfig _config;
  Collective* _resolved_collective = nullptr;
};

/**
 * StatsMutation: Log a stat with a specified delta
 * Logs the stat to the specified stats tracker (game, agent, or collective).
 */
class StatsMutation : public Mutation {
public:
  explicit StatsMutation(const StatsMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    switch (_config.target) {
      case StatsTarget::game: {
        // Log to game-level stats tracker
        if (ctx.game_stats != nullptr) {
          ctx.game_stats->add(_config.stat_name, _config.delta);
        }
        break;
      }
      case StatsTarget::agent: {
        // Log to target agent's stats tracker
        Agent* agent = dynamic_cast<Agent*>(ctx.target);
        if (agent != nullptr) {
          agent->stats.add(_config.stat_name, _config.delta);
        }
        break;
      }
      case StatsTarget::collective: {
        // Log to target's collective's stats tracker
        Collective* coll = ctx.target_collective();
        if (coll != nullptr) {
          coll->stats.add(_config.stat_name, _config.delta);
        }
        break;
      }
    }
  }

private:
  StatsMutationConfig _config;
};

/**
 * FreezeMutation: Freeze target for duration
 * Note: This requires the target to have a freeze mechanism.
 * For now, this is a stub that would need integration with agent freeze system.
 */
class FreezeMutation : public Mutation {
public:
  explicit FreezeMutation(const FreezeMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    // TODO: Integrate with agent freeze system
    // For now, this is a placeholder
    (void)ctx;
    (void)_config;
  }

private:
  FreezeMutationConfig _config;
};

/**
 * ClearInventoryMutation: Clear resources from entity
 */
class ClearInventoryMutation : public Mutation {
public:
  explicit ClearInventoryMutation(const ClearInventoryMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    HasInventory* entity = ctx.resolve(_config.entity);
    if (entity == nullptr) {
      return;
    }

    if (_config.resource_ids.empty()) {
      // Clear all resources
      auto items = entity->inventory.get();
      for (const auto& [item, amount] : items) {
        entity->inventory.update(item, -static_cast<InventoryDelta>(amount));
      }
    } else {
      // Clear specific resources in the list
      for (const auto& resource_id : _config.resource_ids) {
        InventoryQuantity amount = entity->inventory.amount(resource_id);
        entity->inventory.update(resource_id, -static_cast<InventoryDelta>(amount));
      }
    }
  }

private:
  ClearInventoryMutationConfig _config;
};

/**
 * AttackMutation: Combat with weapon/armor/health
 */
class AttackMutation : public Mutation {
public:
  explicit AttackMutation(const AttackMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    if (ctx.actor == nullptr || ctx.target == nullptr) {
      return;
    }

    // Get weapon power from actor
    InventoryQuantity weapon = ctx.actor->inventory.amount(_config.weapon_resource);

    // Get armor from target
    InventoryQuantity armor = ctx.target->inventory.amount(_config.armor_resource);

    // Calculate damage
    float raw_damage = static_cast<float>(weapon) * _config.damage_multiplier;
    float damage = std::max(0.0f, raw_damage - static_cast<float>(armor));

    // Apply damage to target's health
    if (damage > 0) {
      ctx.target->inventory.update(_config.health_resource, -static_cast<InventoryDelta>(damage));
    }
  }

private:
  AttackMutationConfig _config;
};

/**
 * AddTagMutation: Add a tag to an entity
 */
class AddTagMutation : public Mutation {
public:
  explicit AddTagMutation(const AddTagMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    GridObject* obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (obj != nullptr) {
      obj->add_tag(_config.tag_id);
    }
  }

private:
  AddTagMutationConfig _config;
};

/**
 * RemoveTagMutation: Remove a tag from an entity
 */
class RemoveTagMutation : public Mutation {
public:
  explicit RemoveTagMutation(const RemoveTagMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    GridObject* obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (obj != nullptr) {
      obj->remove_tag(_config.tag_id);
    }
  }

private:
  RemoveTagMutationConfig _config;
};

}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_MUTATIONS_MUTATION_HPP_
