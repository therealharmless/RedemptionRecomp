// RedemptionRecomp - Mod menu overlay.

#pragma once

#include <rex/result.h>
#include <rex/ui/ui_system.h>

namespace rex {
class SettingsRegistry;
}  // namespace rex

rex::Result<void> RegisterModMenu(rex::ui::IUISystem& ui);

namespace mod_menu {
// Registers the mod menu settings before the config file is loaded.
rex::Result<void> RegisterModMenuSettings(rex::SettingsRegistry& registry);

// Toggle for the extra wait-loop skip of the Unlock FPS patch.
bool GetFpsUnlockEnabled();
}  // namespace mod_menu
