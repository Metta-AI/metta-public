#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_TYPES_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_TYPES_HPP_

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <string>
#include <variant>

// Rule types for vibe prediction evaluation
struct EventRule {
  std::string stat;
  float min_delta;
  float base_reward;
  int max_horizon;
};

struct RangeRule {
  std::string stat;
  float min_value;  // Use NaN for "no limit"
  float max_value;  // Use NaN for "no limit"
  float base_reward;
  int max_horizon;
};

struct EndStateRule {
  std::string stat;
  float min_value;
  float max_value;
  float base_reward;
  int max_horizon;
};

using VibePredictionRule = std::variant<EventRule, RangeRule, EndStateRule>;

namespace py = pybind11;

inline void bind_vibe_prediction_types(py::module& m) {
  py::class_<EventRule>(m, "EventRule")
      .def(py::init<>())
      .def_readwrite("stat", &EventRule::stat)
      .def_readwrite("min_delta", &EventRule::min_delta)
      .def_readwrite("base_reward", &EventRule::base_reward)
      .def_readwrite("max_horizon", &EventRule::max_horizon);

  py::class_<RangeRule>(m, "RangeRule")
      .def(py::init<>())
      .def_readwrite("stat", &RangeRule::stat)
      .def_readwrite("min_value", &RangeRule::min_value)
      .def_readwrite("max_value", &RangeRule::max_value)
      .def_readwrite("base_reward", &RangeRule::base_reward)
      .def_readwrite("max_horizon", &RangeRule::max_horizon);

  py::class_<EndStateRule>(m, "EndStateRule")
      .def(py::init<>())
      .def_readwrite("stat", &EndStateRule::stat)
      .def_readwrite("min_value", &EndStateRule::min_value)
      .def_readwrite("max_value", &EndStateRule::max_value)
      .def_readwrite("base_reward", &EndStateRule::base_reward)
      .def_readwrite("max_horizon", &EndStateRule::max_horizon);
}

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_TYPES_HPP_
