cmake_minimum_required(VERSION 3.27)
project(thor-look LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
find_package(Qt6 6.11 REQUIRED COMPONENTS Widgets)
find_package(KF6KIO REQUIRED)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
qt_standard_project_setup()

set(theme "${CMAKE_CURRENT_SOURCE_DIR}/..")
execute_process(COMMAND "${Python3_EXECUTABLE}" -I "${theme}/fill.py" "${CMAKE_CURRENT_SOURCE_DIR}/look.h.in"
    OUTPUT_FILE "${CMAKE_CURRENT_BINARY_DIR}/look.h" COMMAND_ERROR_IS_FATAL ANY)

# How KDE's programs are drawn, and square pictures for their file manager.
add_library(thorglass MODULE GlassStyle.cpp Places.h)
add_library(thorpictures MODULE Pictures.cpp)
target_include_directories(thorglass PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
target_link_libraries(thorglass PRIVATE Qt6::Widgets $<COMPILE_ONLY:KF6::KIOFileWidgets>)
target_link_libraries(thorpictures PRIVATE KF6::KIOGui)
set_target_properties(thorglass thorpictures PROPERTIES PREFIX "")
install(TARGETS thorglass DESTINATION lib64/qt6/plugins/styles)
install(TARGETS thorpictures DESTINATION lib64/qt6/plugins/kf6/thumbcreator)

find_package(Qt6 COMPONENTS Test QUIET)
if(Qt6Test_FOUND)
    # Where the test finds the style.
    set_target_properties(thorglass PROPERTIES LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/styles")
    add_executable(places_test test.cpp)
    target_include_directories(places_test PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
    target_link_libraries(places_test PRIVATE Qt6::Test KF6::KIOFileWidgets)
endif()
