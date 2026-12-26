// Native unit tests for adaptive GOP-prefix decisions in kf_scheduling.h.
#include "kf_scheduling.h"

#include <cstdlib>
#include <iostream>
#include <vector>

namespace {

void expect(bool cond, const char* msg)
{
    if (!cond) {
        std::cerr << "FAIL: " << msg << "\n";
        std::exit(1);
    }
}

void expect_near(double a, double b, double eps, const char* msg)
{
    if (a < b - eps || a > b + eps) {
        std::cerr << "FAIL: " << msg << " (" << a << " vs " << b << ")\n";
        std::exit(1);
    }
}

void test_adaptive_prefix()
{
    // fps=1, 4 frames => GOP duration 4 s; rate 0.01 Mbps => budget 5000 B.
    std::vector<size_t> gop = {1000, 2000, 3000, 4000};
    auto d = kf::choose_adaptive_prefix(gop, 0.01, 1.0, 1, 7);
    expect(d.prefix == 1, "only the contiguous prefix fitting 5000 bytes is kept");
    expect_near(d.gop_seconds, 4.0, 1e-9, "GOP seconds");
    expect_near(d.budget_bytes, 5000.0, 1e-6, "GOP budget bytes");

    auto all = kf::choose_adaptive_prefix(gop, 0.1, 1.0, 1, 7);
    expect(all.prefix == 3, "all P/B frames fit a large budget");

    // First P frame is too large, so a later small frame must not be selected.
    std::vector<size_t> gap = {1000, 4000, 100, 100};
    auto contiguous = kf::choose_adaptive_prefix(gap, 0.009, 1.0, 1, 7);
    expect(contiguous.prefix == 0, "prefix must remain contiguous");
    expect_near(contiguous.budget_bytes, 4500.0, 1e-6, "contiguous budget");

    // Margin is applied linearly.
    auto margin = kf::choose_adaptive_prefix(gop, 0.02, 0.5, 1, 7);
    expect_near(margin.budget_bytes, 5000.0, 1e-6, "margin scaling");
    expect(margin.prefix == 1, "margin-scaled prefix");

    // No rate sample yet: fallback prefix is retained.
    auto fallback = kf::choose_adaptive_prefix(gop, 0.0, 0.9, 30, 11);
    expect(fallback.prefix == 11, "rate=0 returns fallback prefix");
    expect_near(fallback.budget_bytes, 0.0, 1e-12, "rate=0 budget");

    auto empty = kf::choose_adaptive_prefix({}, 1.0, 0.9, 30, 5);
    expect(empty.prefix == 5, "empty GOP returns fallback");
}

void test_rate_quantile()
{
    const std::vector<double> samples = {1.0, 5.0, 3.0, 2.0, 4.0};
    expect_near(kf::select_rate_quantile(samples, 0.0), 1.0, 1e-12, "q=0 quantile");
    expect_near(kf::select_rate_quantile(samples, 0.5), 3.0, 1e-12, "q=0.5 quantile");
    expect_near(kf::select_rate_quantile(samples, 1.0), 5.0, 1e-12, "q=1 quantile");
    expect_near(kf::select_rate_quantile(samples, 0.9), 5.0, 1e-12, "q=0.9 quantile");
    // q is clamped outside [0, 1].
    expect_near(kf::select_rate_quantile(samples, -1.0), 1.0, 1e-12, "negative q clamps");
    expect_near(kf::select_rate_quantile(samples, 2.0), 5.0, 1e-12, "q>1 clamps");
}

}  // namespace

int main()
{
    test_adaptive_prefix();
    test_rate_quantile();
    std::cout << "test_kf_scheduling: OK\n";
    return 0;
}
