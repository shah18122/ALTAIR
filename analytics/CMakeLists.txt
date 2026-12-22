# analytics/ - greeks, IV, rolling stats, India VIX (Phase 3).
#
# Header-only. Doubles are permitted here and nowhere near the ledger:
# CLAUDE.md rule 3 allows them in analytics and bans them in money.

add_library(altair_analytics INTERFACE)
add_library(altair::analytics ALIAS altair_analytics)

target_include_directories(altair_analytics INTERFACE ${CMAKE_CURRENT_SOURCE_DIR}/..)
target_link_libraries(altair_analytics INTERFACE
    altair_types
    altair_time
    altair_flags
)

if(ALTAIR_BUILD_TESTS)
    add_executable(altair_binomial_test tests/test_binomial.cpp)
    target_link_libraries(altair_binomial_test PRIVATE altair_analytics altair_flags)
    add_test(NAME binomial COMMAND altair_binomial_test)

    add_executable(altair_advanced_pricers_test tests/test_advanced_pricers.cpp)
    target_link_libraries(altair_advanced_pricers_test PRIVATE altair_analytics altair_flags)
    add_test(NAME analytics_advanced_pricers COMMAND altair_advanced_pricers_test)

    add_executable(altair_greeks_test tests/test_greeks.cpp)
    target_link_libraries(altair_greeks_test PRIVATE altair_analytics altair_flags)
    add_test(NAME greeks COMMAND altair_greeks_test)

    # The vanna-volga smile: pillars reproduced, flat stays flat, the hedge
    # carries vega/vanna/volga, the closed form agrees with the price, and
    # three pillars recover a SABR smile.
    add_executable(altair_vanna_volga_test tests/test_vanna_volga.cpp)
    target_link_libraries(altair_vanna_volga_test PRIVATE altair_analytics altair_flags)
    add_test(NAME vanna_volga COMMAND altair_vanna_volga_test)

    # The option chain as structure-of-arrays, cache-line aligned, one expiry
    # in L1D. Held to black76 on every strike and to put-call parity on every
    # row, because it is a second implementation of the same model and second
    # implementations drift.
    add_executable(altair_chain_soa_test tests/test_chain_soa.cpp)
    target_link_libraries(altair_chain_soa_test PRIVATE altair_analytics altair_flags)
    add_test(NAME chain_soa COMMAND altair_chain_soa_test)

    # The forward an expiry is priced on: median of put-call parity over the nearest strikes.
    add_executable(altair_parity_forward_test tests/test_parity_forward.cpp)
    target_link_libraries(altair_parity_forward_test PRIVATE altair_analytics altair_flags)
    add_test(NAME parity_forward COMMAND altair_parity_forward_test)

    add_executable(altair_iv_test tests/test_iv.cpp)
    target_link_libraries(altair_iv_test PRIVATE altair_analytics altair_flags)
    add_test(NAME iv COMMAND altair_iv_test)

    add_executable(altair_rolling_test tests/test_rolling.cpp)
    target_link_libraries(altair_rolling_test PRIVATE altair_analytics altair_flags)
    add_test(NAME rolling COMMAND altair_rolling_test)

    add_executable(altair_ewma_test tests/test_ewma.cpp)
    target_link_libraries(altair_ewma_test PRIVATE altair_analytics altair_flags)
    add_test(NAME ewma COMMAND altair_ewma_test)

    add_executable(altair_hurst_test tests/test_hurst.cpp)
    target_link_libraries(altair_hurst_test PRIVATE altair_analytics altair_flags)
    add_test(NAME hurst COMMAND altair_hurst_test)

    add_executable(altair_forecast_metrics_test tests/test_forecast_metrics.cpp)
    target_link_libraries(altair_forecast_metrics_test PRIVATE altair_analytics altair_flags)
    add_test(NAME forecast_metrics COMMAND altair_forecast_metrics_test
             ${CMAKE_SOURCE_DIR}/dataset/spot/nifty/1d/all.csv)

    add_executable(altair_svi_test tests/test_svi.cpp)
    target_link_libraries(altair_svi_test PRIVATE altair_analytics altair_flags)
    add_test(NAME svi COMMAND altair_svi_test)

    add_executable(altair_svi_fit_test tests/test_svi_fit.cpp)
    target_link_libraries(altair_svi_fit_test PRIVATE altair_analytics altair_flags)
    add_test(NAME svi_fit COMMAND altair_svi_fit_test)

    add_executable(altair_greeks2_test tests/test_greeks2.cpp)
    target_link_libraries(altair_greeks2_test PRIVATE altair_analytics altair_flags)
    add_test(NAME greeks2 COMMAND altair_greeks2_test)

    add_executable(altair_vix_test tests/test_vix.cpp)
    target_link_libraries(altair_vix_test PRIVATE altair_analytics altair_flags)
    add_test(NAME vix COMMAND altair_vix_test)

    # Avellaneda-Stoikov: the closed-form quotes, the sell-only ask for
    # options, and k recovered from exponential excursions.
    add_executable(altair_avellaneda_stoikov_test tests/test_avellaneda_stoikov.cpp)
    target_link_libraries(altair_avellaneda_stoikov_test PRIVATE altair_analytics altair_flags)
    add_test(NAME avellaneda_stoikov COMMAND altair_avellaneda_stoikov_test)

    add_executable(altair_derivatives_test tests/test_derivatives.cpp)
    target_link_libraries(altair_derivatives_test PRIVATE altair_analytics altair_flags)
    add_test(NAME derivatives COMMAND altair_derivatives_test)

    add_executable(altair_american_test tests/test_american.cpp)
    target_link_libraries(altair_american_test PRIVATE altair_analytics altair_flags)
    add_test(NAME american COMMAND altair_american_test)



    # P14-01/02/03. GARCH, GJR, and the volatility horse race against the EWMA
    # already in this directory. QUANTLAB found EWMA wins on QLIKE; whether
    # that holds on 36 years of NIFTY is the experiment.
    add_executable(altair_garch_test tests/test_garch.cpp)
    target_link_libraries(altair_garch_test PRIVATE altair_analytics altair_flags)
    target_compile_definitions(altair_garch_test PRIVATE
        ALTAIR_DATASET_DIR="${CMAKE_SOURCE_DIR}/dataset")
    add_test(NAME analytics_garch COMMAND altair_garch_test)

    # HAR realised-variance forecast: beats a constant on persistent variance,
    # and never reads past the forecast day.
    add_executable(altair_har_rv_test tests/test_har_rv.cpp)
    target_link_libraries(altair_har_rv_test PRIVATE altair_analytics altair_flags)
    add_test(NAME analytics_har_rv COMMAND altair_har_rv_test)

    # The short-gamma desk's arithmetic (breakeven move, hedge bands, locked-in
    # vol, time-weighted vega, spread in vols), held to Gleadall's worked examples.
    add_executable(altair_gamma_trading_test tests/test_gamma_trading.cpp)
    target_link_libraries(altair_gamma_trading_test PRIVATE altair_analytics altair_flags)
    add_test(NAME analytics_gamma_trading COMMAND altair_gamma_trading_test)

    # Nations' option math: asymmetric spot-vol slope, probability of loss at
    # expiry, skew premium in rupees, compounded yield.
    add_executable(altair_option_math_test tests/test_option_math.cpp)
    target_link_libraries(altair_option_math_test PRIVATE altair_analytics altair_flags)
    add_test(NAME analytics_option_math COMMAND altair_option_math_test)

    # Ianieri's volatility cone: realised-vol windows by horizon, and where an
    # IV ranks among them, point in time.
    add_executable(altair_vol_cone_test tests/test_vol_cone.cpp)
    target_link_libraries(altair_vol_cone_test PRIVATE altair_analytics altair_flags)
    add_test(NAME analytics_vol_cone COMMAND altair_vol_cone_test)

    add_executable(altair_vol_surface_test tests/test_vol_surface.cpp)
    target_link_libraries(altair_vol_surface_test PRIVATE altair_analytics altair_flags)
    add_test(NAME analytics_vol_surface COMMAND altair_vol_surface_test)

    # P14-04/05. Kalman filter, Joseph form, validated on the NIFTY
    # spot-versus-futures pair where the hedge ratio is known to be 1.
    add_executable(altair_kalman_test tests/test_kalman.cpp)
    target_link_libraries(altair_kalman_test PRIVATE altair_analytics altair_flags)
    target_compile_definitions(altair_kalman_test PRIVATE
        ALTAIR_DATASET_DIR="${CMAKE_SOURCE_DIR}/dataset")
    add_test(NAME analytics_kalman COMMAND altair_kalman_test)

    # P17-02/03 + P14-06. SABR with its arbitrage check, Dupire local vol, and
    # a hidden Markov model read against the separation the same fitter finds
    # in pure noise.
    add_executable(altair_surface_hmm_test tests/test_surface_hmm.cpp)
    target_link_libraries(altair_surface_hmm_test PRIVATE altair_analytics altair_flags)
    target_compile_definitions(altair_surface_hmm_test PRIVATE
        ALTAIR_DATASET_DIR="${CMAKE_SOURCE_DIR}/dataset")
    add_test(NAME analytics_surface_hmm COMMAND altair_surface_hmm_test)
endif()

# SoA versus AoS at L1, L2, L3 and RAM working sets. An EXECUTABLE, not a test:
# timing under a parallel ctest run is noise, and a latency number that fails
# the build on a busy afternoon teaches everybody to ignore latency numbers.
if(ALTAIR_BUILD_BENCH)
    add_executable(altair_bench_chain bench/bench_chain.cpp)
    target_link_libraries(altair_bench_chain PRIVATE altair_analytics altair_flags)
endif()
