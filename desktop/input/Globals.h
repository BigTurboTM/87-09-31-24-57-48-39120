#pragma once

#include <cstdint>

struct wl_interface;

namespace Globals {
// Asks the compositor for one of its interfaces. Null if it has none, or an
// older one. Its events come in with Qt's.
void *bind(const wl_interface *interface, uint32_t version);
}
