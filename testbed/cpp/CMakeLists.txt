cmake_minimum_required(VERSION 3.16)
project(kf_moq CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(quicr CONFIG REQUIRED)

add_executable(kf_publisher kf_publisher.cpp)
target_link_libraries(kf_publisher PRIVATE quicr::quicr)

add_executable(kf_subscriber kf_subscriber.cpp)
target_link_libraries(kf_subscriber PRIVATE quicr::quicr)

include(CTest)
if(BUILD_TESTING)
  add_executable(test_kf_common tests/test_kf_common.cpp)
  target_include_directories(test_kf_common PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
  add_test(NAME kf_common COMMAND test_kf_common)

  add_executable(test_kf_scheduling tests/test_kf_scheduling.cpp)
  target_include_directories(test_kf_scheduling PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
  add_test(NAME kf_scheduling COMMAND test_kf_scheduling)

  add_executable(test_kf_reassembly tests/test_kf_reassembly.cpp)
  target_include_directories(test_kf_reassembly PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
  add_test(NAME kf_reassembly COMMAND test_kf_reassembly)

  add_executable(test_wire_ttl tests/test_wire_ttl.cpp)
  target_link_libraries(test_wire_ttl PRIVATE quicr::quicr)
  add_test(NAME wire_ttl COMMAND test_wire_ttl)

  add_executable(test_wire_ttl_serialization tests/test_wire_ttl_serialization.cpp)
  target_link_libraries(test_wire_ttl_serialization PRIVATE quicr::quicr)
  add_test(NAME wire_ttl_serialization COMMAND test_wire_ttl_serialization)

  if(UNIX)
    add_executable(test_laps_wire_ttl_integration tests/test_laps_wire_ttl_integration.cpp)
    add_test(NAME laps_wire_ttl_integration COMMAND test_laps_wire_ttl_integration)
    set_tests_properties(laps_wire_ttl_integration PROPERTIES TIMEOUT 30)

    add_executable(test_priority_integration tests/test_priority_integration.cpp)
    add_test(NAME priority_integration COMMAND test_priority_integration)
    set_tests_properties(priority_integration PROPERTIES TIMEOUT 30)
  endif()
endif()
