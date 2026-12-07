# live/ -- the live terminal's engine side: which contracts stream, ticks into
# bars, the models that run on them, and the paper book that trades their
# signals. Header-only. Reads prices from altair_price_service's loopback bus;
# links no broker and no OMS, so nothing here can place an order.
add_library(altair_live INTERFACE)
add_library(altair::live ALIAS altair_live)
target_include_directories(altair_live INTERFACE ${CMAKE_CURRENT_SOURCE_DIR}/..)
target_link_libraries(altair_live INTERFACE altair_server altair_analytics altair_strategies)

if(ALTAIR_BUILD_TESTS)
    add_executable(altair_live_universe_test tests/test_universe.cpp)
    target_link_libraries(altair_live_universe_test PRIVATE altair_live)
    add_test(NAME live_universe COMMAND altair_live_universe_test)

    add_executable(altair_live_basket_alpha_test tests/test_basket_alpha.cpp)
    target_link_libraries(altair_live_basket_alpha_test PRIVATE altair_live)
    add_test(NAME live_basket_alpha COMMAND altair_live_basket_alpha_test)

    add_executable(altair_live_pair_trading_test tests/test_pair_trading.cpp)
    target_link_libraries(altair_live_pair_trading_test PRIVATE altair_live)
    add_test(NAME live_pair_trading COMMAND altair_live_pair_trading_test)

    add_executable(altair_live_instrument_master_test tests/test_instrument_master.cpp)
    target_link_libraries(altair_live_instrument_master_test PRIVATE altair_live)
    add_test(NAME live_instrument_master COMMAND altair_live_instrument_master_test)

    add_executable(altair_live_tape_player_test tests/test_tape_player.cpp)
    target_link_libraries(altair_live_tape_player_test PRIVATE altair_live)
    add_test(NAME live_tape_player COMMAND altair_live_tape_player_test)

    add_executable(altair_live_scoreboard_test tests/test_scoreboard.cpp)
    target_link_libraries(altair_live_scoreboard_test PRIVATE altair_live)
    add_test(NAME live_scoreboard COMMAND altair_live_scoreboard_test)

    add_executable(altair_live_sim_test tests/test_sim.cpp)
    target_link_libraries(altair_live_sim_test PRIVATE altair_live)
    add_test(NAME live_sim COMMAND altair_live_sim_test)

    add_executable(altair_live_engine_test tests/test_engine.cpp)
    target_link_libraries(altair_live_engine_test PRIVATE altair_live)
    add_test(NAME live_engine COMMAND altair_live_engine_test)

    add_executable(altair_live_execution_test tests/test_execution.cpp)
    target_link_libraries(altair_live_execution_test PRIVATE altair_live)
    add_test(NAME live_execution COMMAND altair_live_execution_test)

    add_executable(altair_live_tape_test tests/test_tape.cpp)
    target_link_libraries(altair_live_tape_test PRIVATE altair_live)
    add_test(NAME live_tape COMMAND altair_live_tape_test)

    add_executable(altair_live_ledger_test tests/test_ledger.cpp)
    target_link_libraries(altair_live_ledger_test PRIVATE altair_live)
    add_test(NAME live_ledger COMMAND altair_live_ledger_test)

    add_executable(altair_live_report_test tests/test_report.cpp)
    target_link_libraries(altair_live_report_test PRIVATE altair_live)
    add_test(NAME live_report COMMAND altair_live_report_test)

    add_executable(altair_live_readiness_test tests/test_readiness.cpp)
    target_link_libraries(altair_live_readiness_test PRIVATE altair_live)
    add_test(NAME live_readiness COMMAND altair_live_readiness_test)

    add_executable(altair_live_arbitrage_test tests/test_arbitrage.cpp)
    target_link_libraries(altair_live_arbitrage_test PRIVATE altair_live)
    add_test(NAME live_arbitrage COMMAND altair_live_arbitrage_test)

    add_executable(altair_live_threshold_test tests/test_threshold.cpp)
    target_link_libraries(altair_live_threshold_test PRIVATE altair_live)
    add_test(NAME live_threshold COMMAND altair_live_threshold_test)

    add_executable(altair_live_straddle_test tests/test_straddle.cpp)
    target_link_libraries(altair_live_straddle_test PRIVATE altair_live)
    add_test(NAME live_straddle COMMAND altair_live_straddle_test)

    add_executable(altair_live_vol_surface_test tests/test_vol_surface_model.cpp)
    target_link_libraries(altair_live_vol_surface_test PRIVATE altair_live)
    add_test(NAME live_vol_surface COMMAND altair_live_vol_surface_test)

    add_executable(altair_live_desk_trader_test tests/test_desk_trader.cpp)
    target_link_libraries(altair_live_desk_trader_test PRIVATE altair_live)
    add_test(NAME live_desk_trader COMMAND altair_live_desk_trader_test)

    add_executable(altair_live_option_arb_test tests/test_option_arb.cpp)
    target_link_libraries(altair_live_option_arb_test PRIVATE altair_live)
    add_test(NAME live_option_arb COMMAND altair_live_option_arb_test)

    add_executable(altair_live_obi_trader_test tests/test_obi_trader.cpp)
    target_link_libraries(altair_live_obi_trader_test PRIVATE altair_live)
    target_compile_definitions(altair_live_obi_trader_test PRIVATE ALTAIR_SOURCE_DIR="${CMAKE_SOURCE_DIR}")
    add_test(NAME live_obi_trader COMMAND altair_live_obi_trader_test)
    add_executable(altair_live_obi_quoter_test tests/test_obi_quoter.cpp)
    target_link_libraries(altair_live_obi_quoter_test PRIVATE altair_live)
    add_test(NAME live_obi_quoter COMMAND altair_live_obi_quoter_test)

    add_executable(altair_live_exec_study_test tests/test_exec_study.cpp)
    target_link_libraries(altair_live_exec_study_test PRIVATE altair_live)
    add_test(NAME live_exec_study COMMAND altair_live_exec_study_test)

    add_executable(altair_live_diffusion_test tests/test_diffusion.cpp)
    target_link_libraries(altair_live_diffusion_test PRIVATE altair_live)
    add_test(NAME live_diffusion COMMAND altair_live_diffusion_test)
endif()
