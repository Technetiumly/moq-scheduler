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
