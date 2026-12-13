cmake_minimum_required(VERSION 3.20)
project(badge-firmware C)

# Demo only: this tree is intentionally not wired to a full CH32V toolchain.
add_executable(badge-firmware src/main.c)
target_include_directories(badge-firmware PRIVATE src)
