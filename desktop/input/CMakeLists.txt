cmake_minimum_required(VERSION 3.21)
project(thor-input LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
find_package(Qt6 6.11 REQUIRED COMPONENTS Gui GuiPrivate Qml Quick ShaderTools)
find_package(PkgConfig REQUIRED)
pkg_check_modules(XKBCOMMON REQUIRED IMPORTED_TARGET xkbcommon)
pkg_check_modules(WAYLAND REQUIRED IMPORTED_TARGET wayland-client)
pkg_check_modules(XCB REQUIRED IMPORTED_TARGET xcb)
find_program(WAYLAND_SCANNER wayland-scanner REQUIRED)
qt_standard_project_setup(REQUIRES 6.7)

foreach(protocol wlr-virtual-pointer-unstable-v1 virtual-keyboard-unstable-v1 input-method-unstable-v2)
    set(xml "${CMAKE_CURRENT_SOURCE_DIR}/protocols/${protocol}.xml")
    add_custom_command(OUTPUT ${protocol}.h COMMAND ${WAYLAND_SCANNER} client-header "${xml}" ${protocol}.h DEPENDS "${xml}")
    add_custom_command(OUTPUT ${protocol}.c COMMAND ${WAYLAND_SCANNER} private-code "${xml}" ${protocol}.c DEPENDS "${xml}")
    list(APPEND protocols ${protocol}.h ${protocol}.c)
endforeach()

# What doesn't need a compositor, for the tests too.
set(pad pad/padkey.cpp pad/padkeyboard.cpp pad/trackpad.cpp pad/typedtext.cpp pad/wordfixer.cpp pad/corrections.cpp
    pad/aim.cpp pad/learnedwords.cpp pad/textlearner.cpp pad/typingmemory.cpp pad/wordmodel.cpp pad/wordpredictor.cpp
    pad/reflection.cpp pad/glassshape.cpp)

qt_add_qml_module(thor_input
    URI Thor.Input
    VERSION 1.0
    OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/Thor/Input"
    SOURCES InputSink.h KeyReader.h VirtualInput.h VirtualInput.cpp KernelInput.h KernelInput.cpp Globals.h Globals.cpp TextField.h TextField.cpp PadArea.h PadArea.cpp
        FramePace.h FramePace.cpp Gamepad.h Gamepad.cpp
        GameWindow.h GameWindow.cpp WindowTouches.h WindowTouches.cpp SystemKey.h SystemKey.cpp ImageTexture.h ImageTexture.cpp ${pad}
    QML_FILES PadView.qml KeyLabel.qml WordBar.qml
)
qt_add_shaders(thor_input shaders PREFIX /thor/input BASE pad FILES pad/gather.frag pad/fall.frag pad/glass.frag)
# For the first setup.
qt_add_shaders(thor_input ribbon PREFIX /thor/input BASE ribbon FILES ribbon/ribbon.vert ribbon/ribbon.frag ribbon/pane.frag)
target_sources(thor_input PRIVATE ${protocols})
target_include_directories(thor_input PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_CURRENT_BINARY_DIR}")
target_link_libraries(thor_input PRIVATE Qt6::GuiPrivate Qt6::Quick PkgConfig::XKBCOMMON PkgConfig::WAYLAND PkgConfig::XCB)
set_target_properties(thor_inputplugin PROPERTIES INSTALL_RPATH "$ORIGIN")

find_package(Qt6 COMPONENTS GuiPrivate Test QUIET)
if(Qt6Test_FOUND AND Qt6GuiPrivate_FOUND)
    qt_add_executable(pad_test pad/test.cpp ${pad})
    target_compile_definitions(pad_test PRIVATE WORDS="${CMAKE_CURRENT_SOURCE_DIR}/pad")
    target_link_libraries(pad_test PRIVATE Qt6::Gui Qt6::Test)

    qt_add_executable(area_test area_test.cpp PadArea.h PadArea.cpp TextField.h TextField.cpp Globals.h Globals.cpp
        InputSink.h KeyReader.h ${pad} ${protocols})
    target_compile_definitions(area_test PRIVATE WORDS="${CMAKE_CURRENT_SOURCE_DIR}/pad/words-en.txt")
    target_include_directories(area_test PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
    target_link_libraries(area_test PRIVATE Qt6::GuiPrivate Qt6::Quick Qt6::Test PkgConfig::XKBCOMMON PkgConfig::WAYLAND)

    qt_add_executable(touches_test touches_test.cpp WindowTouches.h WindowTouches.cpp)
    target_link_libraries(touches_test PRIVATE Qt6::GuiPrivate Qt6::Test)

    qt_add_executable(gamepad_test gamepad_test.cpp Gamepad.h Gamepad.cpp)
    target_link_libraries(gamepad_test PRIVATE Qt6::Qml Qt6::Test)
endif()
