#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <vector>

namespace kf {

struct PrefixDecision
{
    int prefix = -1;           // number of P/B objects kept in the current GOP
    double budget_bytes = 0.0; // margin * pacing_rate * GOP duration
    double gop_seconds = 0.0;
};

// Return the longest contiguous P/B prefix whose encoded bytes fit into
// margin * rate * T_GOP. `gop_bytes` starts with the I-frame and is followed by
// the P/B frames of one GOP. A rate of 0 falls back to `fallback_prefix`.
inline PrefixDecision choose_adaptive_prefix(const std::vector<size_t>& gop_bytes,
                                             double rate_mbps,
                                             double margin,
                                             int fps,
                                             int fallback_prefix)
{
    PrefixDecision decision;
    decision.prefix = fallback_prefix;
    if (gop_bytes.empty() || rate_mbps <= 0.0 || fps <= 0) {
        return decision;
    }

    decision.gop_seconds = static_cast<double>(gop_bytes.size()) / static_cast<double>(fps);
    decision.budget_bytes =
      std::max(0.0, margin) * (rate_mbps * 1e6 / 8.0) * decision.gop_seconds;

    double used = static_cast<double>(gop_bytes.front());
    int kept = 0;
    for (size_t k = 1; k < gop_bytes.size(); ++k) {
        const double sz = static_cast<double>(gop_bytes[k]);
        if (used + sz <= decision.budget_bytes) {
            used += sz;
            ++kept;
        } else {
            break;
        }
    }
    decision.prefix = kept;
    return decision;
}

// Pick the q-quantile of recent pacing-rate samples. Caller ensures non-empty.
inline double select_rate_quantile(std::vector<double> samples, double q)
{
    std::sort(samples.begin(), samples.end());
    const size_t idx = static_cast<size_t>(std::floor(
      std::clamp(q, 0.0, 1.0) * static_cast<double>(samples.size() - 1) + 0.5));
    return samples[std::min(idx, samples.size() - 1)];
}

}  // namespace kf
