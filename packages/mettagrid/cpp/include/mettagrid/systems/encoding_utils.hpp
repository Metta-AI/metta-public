#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_ENCODING_UTILS_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_ENCODING_UTILS_HPP_

#include <vector>

#include "core/grid_object.hpp"

// Shared helper for multi-token encoding
// Returns tokens with sequential feature IDs starting from base_feature_id
inline std::vector<PartialObservationToken> encode_multi_token_value(ObservationType base_feature_id,
                                                                     uint32_t value,
                                                                     unsigned int token_value_base) {
  std::vector<PartialObservationToken> tokens;

  uint32_t remaining = value;
  ObservationType current_feature_id = base_feature_id;

  // Base token (always emitted)
  tokens.push_back({current_feature_id, static_cast<ObservationType>(remaining % token_value_base)});
  remaining /= token_value_base;
  current_feature_id++;

  // Higher-order tokens (only if needed)
  while (remaining > 0) {
    tokens.push_back({current_feature_id, static_cast<ObservationType>(remaining % token_value_base)});
    remaining /= token_value_base;
    current_feature_id++;
  }

  return tokens;
}

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_ENCODING_UTILS_HPP_
