#include <algorithm>

namespace ov_spike {

double ClampSpikeValue(double value) {
  return std::max(0.0, std::min(value, 1.0));
}

double NormalizeSpikeVector(double x, double y) {
  const double total = x + y;
  if (total == 0.0) {
    return 0.0;
  }
  return ClampSpikeValue(x / total);
}

double BuildSpikeProjectionContext(double x, double y) {
  return NormalizeSpikeVector(x, y);
}

double RunSpikeProjection(double x, double y) {
  return BuildSpikeProjectionContext(x, y);
}

}  // namespace ov_spike
