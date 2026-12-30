cmake_minimum_required(VERSION 3.21)
project(thor-files LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
find_package(Qt6 6.11 REQUIRED COMPONENTS DBus Gui Qml)
qt_standard_project_setup(REQUIRES 6.7)

set(files FilePortal.h FilePortal.cpp FolderModel.h FolderModel.cpp)
qt_add_qml_module(thor_files
    URI Thor.Files
    VERSION 1.0
    OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/Thor/Files"
    SOURCES ${files}
)
target_include_directories(thor_files PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
target_link_libraries(thor_files PRIVATE Qt6::DBus Qt6::Gui Qt6::Qml)
set_target_properties(thor_filesplugin PROPERTIES INSTALL_RPATH "$ORIGIN")

find_package(Qt6 COMPONENTS Test QUIET)
if(Qt6Test_FOUND)
    qt_add_executable(files_test test.cpp ${files})
    target_link_libraries(files_test PRIVATE Qt6::DBus Qt6::Gui Qt6::Qml Qt6::Test)
endif()
