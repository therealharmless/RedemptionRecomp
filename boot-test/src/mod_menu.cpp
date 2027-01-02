// RedemptionRecomp - Mod menu overlay.
//
// The menu draws categories for money, stats, weapons, horses, textures and
// system information. Actions are queued to the guest thread and run through
// the RDR1 native bridge.

#include "mod_menu.h"

#include "mod_natives.h"

#include <imgui.h>

#include <rex/app/app.h>
#include <rex/logging/log_category.h>
#include <rex/result.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/ui/dialog.h>
#include <rex/ui/ui_system.h>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iterator>
#include <memory>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace {

using mod_natives::F32;

constexpr int kMaxMoney = 999999;

class ModMenuSettings final : public rex::SettingOwner {
 public:
  ModMenuSettings() : SettingOwner("mod_menu") {}
  REX_SETTING(bool, fps_unlock, false,
              "Unlock framerates above 60 FPS with VSync off (experimental)");
};

ModMenuSettings& GetModMenuSettings() {
  static ModMenuSettings settings;
  return settings;
}

struct WeaponEntry {
  const char* name;
  int enum_value;
};

constexpr WeaponEntry kWeapons[] = {
    {"Volcanic Pistol", 0},        {"Semi-Auto Pistol", 1},
    {"High Power Pistol", 2},      {"Mauser Pistol", 3},
    {"Cattleman Revolver", 4},     {"Schofield Revolver", 5},
    {"Double-Action Revolver", 6}, {"LeMat Revolver", 7},
    {"Carbine Repeater", 8},       {"Winchester Repeater", 9},
    {"Henry Repeater", 10},        {"Evans Repeater", 11},
    {"Springfield Rifle", 12},     {"Bolt Action Rifle", 13},
    {"Buffalo Rifle", 14},         {"Sawed-Off Shotgun", 15},
    {"Double-Barrel Shotgun", 16}, {"Pump-Action Shotgun", 17},
    {"Semi-Auto Shotgun", 18},     {"Rolling Block Sniper", 19},
    {"Carcano Sniper", 20},        {"Lasso", 21},
    {"Knife", 22},                 {"Fire Bottle", 23},
    {"Dynamite", 24},              {"Throwing Knife", 25},
};
constexpr int kWeaponCount = static_cast<int>(std::size(kWeapons));

struct HorseEntry {
  const char* name;
  int actor_enum;
};

constexpr HorseEntry kHorseTypes[] = {
    {"Horse 01", 976},
    {"Saddle Horse", 995},
    {"Horse Male", 994},
};
constexpr int kHorseTypeCount = static_cast<int>(std::size(kHorseTypes));

struct MenuState {
  std::mutex mutex;
  std::string status = "Ready. Press F5 to toggle.";
  bool has_player = false;
  rex::u32 actor = 0;
  float health = 0.0f;
  float max_health = 0.0f;
  rex::u32 mount = 0;
  float mount_health = 0.0f;
  float mount_stamina = 0.0f;
  bool has_money = false;
  int money = 0;
};

MenuState& State() {
  static MenuState state;
  return state;
}

// The graphics module resolves a relative HD textures folder against the executable folder.
std::filesystem::path GetExecutableDirectory() {
#ifdef _WIN32
  wchar_t module_path[MAX_PATH];
  const DWORD length = GetModuleFileNameW(nullptr, module_path, MAX_PATH);
  if (length > 0 && length < MAX_PATH) {
    return std::filesystem::path(module_path).parent_path();
  }
#endif
  std::error_code ec;
  return std::filesystem::current_path(ec);
}

struct Snapshot {
  std::string status;
  bool has_player = false;
  rex::u32 actor = 0;
  float health = 0.0f;
  float max_health = 0.0f;
  rex::u32 mount = 0;
  float mount_health = 0.0f;
  float mount_stamina = 0.0f;
  bool has_money = false;
  int money = 0;
};

Snapshot TakeSnapshot() {
  auto& state = State();
  std::lock_guard<std::mutex> lock(state.mutex);
  Snapshot s;
  s.status = state.status;
  s.has_player = state.has_player;
  s.actor = state.actor;
  s.health = state.health;
  s.max_health = state.max_health;
  s.mount = state.mount;
  s.mount_health = state.mount_health;
  s.mount_stamina = state.mount_stamina;
  s.has_money = state.has_money;
  s.money = state.money;
  return s;
}

void SetStatus(const std::string& text) {
  {
    auto& state = State();
    std::lock_guard<std::mutex> lock(state.mutex);
    state.status = text;
  }
  REXLOG_INFO("ModMenu: {}", text);
}

void StoreStats(bool has_player, rex::u32 actor, float health, float max_health,
                rex::u32 mount, float mount_health, float mount_stamina) {
  auto& state = State();
  std::lock_guard<std::mutex> lock(state.mutex);
  state.has_player = has_player;
  state.actor = actor;
  state.health = health;
  state.max_health = max_health;
  state.mount = mount;
  state.mount_health = mount_health;
  state.mount_stamina = mount_stamina;
}

void StoreMoney(bool has_money, int money) {
  auto& state = State();
  std::lock_guard<std::mutex> lock(state.mutex);
  state.has_money = has_money;
  state.money = money;
}

// Stores Display tab changes in the app config file beside the executable.
void SetDisplayStatus(const std::string& text) {
  std::string message = text;
  if (auto status = rex::app::SaveSettings(); !status) {
    REXLOG_WARN("ModMenu: could not save display settings: {}",
                status.error().GetDescription());
    message += " (not saved)";
  }
  SetStatus(message);
}

// Guest-thread helpers.

rex::u32 GetPlayerActor(mod_natives::NativeInvoker& inv) {
  rex::u32 actor = 0;
  if (!inv.InvokeU32(mod_natives::kGetPlayerActor, {0u}, actor)) return 0;
  return actor;
}

rex::u32 GetHorseHandle(mod_natives::NativeInvoker& inv, rex::u32 actor) {
  rex::u32 mount = 0;
  if (!inv.InvokeU32(mod_natives::kGetMostRecentMount, {actor}, mount) || mount == 0) {
    inv.InvokeU32(mod_natives::kGetActorsHorse, {actor}, mount);
  }
  if (mount == 0) {
    inv.InvokeU32(mod_natives::kGetMount, {actor}, mount);
  }
  return mount;
}

bool RefreshStatsNow(mod_natives::NativeInvoker& inv, rex::u32 actor) {
  float health = 0.0f;
  float max_health = 0.0f;
  const bool got_health =
      inv.InvokeFloat(mod_natives::kGetActorHealth, {actor}, health);
  const bool got_max =
      inv.InvokeFloat(mod_natives::kGetActorMaxHealth, {actor}, max_health);
  if (!got_health && !got_max) {
    StoreStats(true, actor, 0.0f, 0.0f, 0, 0.0f, 0.0f);
    return false;
  }
  const rex::u32 mount = GetHorseHandle(inv, actor);
  float mount_health = 0.0f;
  float mount_stamina = 0.0f;
  if (mount != 0) {
    inv.InvokeFloat(mod_natives::kGetActorHealth, {mount}, mount_health);
    inv.InvokeFloat(mod_natives::kHorseGetCurrFreshness, {mount}, mount_stamina);
  }
  StoreStats(true, actor, health, max_health, mount, mount_health, mount_stamina);
  return true;
}

void QueueRefresh() {
  mod_natives::QueueAction([](mod_natives::NativeInvoker& inv) {
    float money = 0.0f;
    if (mod_natives::ReadMoneyStat(money)) {
      StoreMoney(true, static_cast<int>(money));
    } else {
      StoreMoney(false, 0);
    }
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      StoreStats(false, 0, 0.0f, 0.0f, 0, 0.0f, 0.0f);
      SetStatus("Player actor is not available yet");
      return;
    }
    if (!RefreshStatsNow(inv, actor)) {
      SetStatus("Player found, but health natives are not available");
      return;
    }
    SetStatus("Player stats refreshed");
  });
}

void QueueSetMoney(int amount) {
  mod_natives::QueueAction([amount](mod_natives::NativeInvoker& inv) {
    float old_money_f = 0.0f;
    if (!mod_natives::ReadMoneyStat(old_money_f)) {
      SetStatus("Money stat is not ready yet");
      return;
    }
    if (!mod_natives::WriteMoneyStat(static_cast<float>(amount))) {
      SetStatus("Could not write the money stat");
      return;
    }
    const int old_money = static_cast<int>(old_money_f);
    StoreMoney(true, amount);

    // Refresh the game's money text and show the cash-change alert, like the
    // game's own add-money routine does.
    const rex::u32 money_text = inv.WriteString(0x340, "nMoneyText");
    const rex::u32 amount_text = inv.WriteString(0x360, "Dmoney_amount");
    if (money_text != 0 && amount_text != 0) {
      inv.Invoke(mod_natives::kUiSetMoney,
                 {money_text, amount_text, static_cast<rex::u32>(amount)});
    }
    const rex::u32 alert_text =
        inv.WriteString(0x380, "HUD_MENU_MESSAGE_BOX_ALERT_MASTER");
    const rex::u32 meta = mod_natives::StatsMeta();
    if (alert_text != 0 && meta != 0) {
      inv.Invoke(mod_natives::kPrintMoney,
                 {meta, static_cast<rex::u32>(old_money),
                  static_cast<rex::u32>(amount - old_money), F32(7.5f), 0u,
                  alert_text});
    }

    char buffer[128];
    std::snprintf(buffer, sizeof(buffer), "Set money to $%d (was $%d)", amount,
                  old_money);
    SetStatus(buffer);
  });
}

void QueueSetHonor(float value) {
  mod_natives::QueueAction([value](mod_natives::NativeInvoker& inv) {
    if (!inv.Invoke(mod_natives::kSetPlayerCurrentHonor,
                    {0u, F32(value)})) {
      SetStatus("Honor native is not available");
      return;
    }
    char buffer[96];
    std::snprintf(buffer, sizeof(buffer), "Set honor to %.0f", value);
    SetStatus(buffer);
  });
}

void QueueSetFame(float value) {
  mod_natives::QueueAction([value](mod_natives::NativeInvoker& inv) {
    if (!inv.Invoke(mod_natives::kSetPlayerCurrentNotoriety,
                    {0u, F32(value)})) {
      SetStatus("Fame native is not available");
      return;
    }
    char buffer[96];
    std::snprintf(buffer, sizeof(buffer), "Set fame (notoriety) to %.0f", value);
    SetStatus(buffer);
  });
}

void QueueToggleActorFlag(rex::u32 hash, bool value, const char* on_text,
                          const char* off_text) {
  mod_natives::QueueAction([hash, value, on_text, off_text](
                               mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    if (!inv.Invoke(hash, {actor, value ? 1u : 0u})) {
      SetStatus("Player toggle native is not available");
      return;
    }
    SetStatus(value ? on_text : off_text);
  });
}

void QueueHealPlayer() {
  mod_natives::QueueAction([](mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    float max_health = 0.0f;
    if (!inv.InvokeFloat(mod_natives::kGetActorMaxHealth, {actor}, max_health) ||
        max_health <= 0.0f) {
      max_health = 100.0f;
    }
    if (!inv.Invoke(mod_natives::kSetActorHealth, {actor, F32(max_health)})) {
      SetStatus("Heal native is not available");
      return;
    }
    RefreshStatsNow(inv, actor);
    char buffer[96];
    std::snprintf(buffer, sizeof(buffer), "Healed player to %.0f HP", max_health);
    SetStatus(buffer);
  });
}

void QueueFillDeadEye() {
  mod_natives::QueueAction([](mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    if (!inv.Invoke(mod_natives::kSetPlayerDeadeyePoints,
                    {actor, F32(100.0f), 0u})) {
      SetStatus("Dead Eye native is not available");
      return;
    }
    SetStatus("Filled Dead Eye meter");
  });
}

void QueueGiveWeapon(int weapon_index, const char* name) {
  mod_natives::QueueAction([weapon_index, name](mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    const rex::u32 weapon = static_cast<rex::u32>(kWeapons[weapon_index].enum_value);
    if (!inv.Invoke(mod_natives::kGiveWeaponToActor,
                    {actor, weapon, F32(200.0f), 1u, 0u})) {
      SetStatus("Weapon native is not available");
      return;
    }
    SetStatus(std::string("Gave ") + name + " with 200 ammo");
  });
}

void QueueGiveWeaponSet(const int* indices, int count, const char* label) {
  std::vector<int> list(indices, indices + count);
  mod_natives::QueueAction([list = std::move(list), label](
                               mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    int given = 0;
    for (int index : list) {
      if (index < 0 || index >= kWeaponCount) continue;
      const rex::u32 weapon = static_cast<rex::u32>(kWeapons[index].enum_value);
      if (inv.Invoke(mod_natives::kGiveWeaponToActor,
                     {actor, weapon, F32(200.0f), 1u, 0u})) {
        ++given;
      }
    }
    char buffer[128];
    std::snprintf(buffer, sizeof(buffer), "%s: gave %d weapons", label, given);
    SetStatus(buffer);
  });
}

void QueueHorseToggle(bool value) {
  mod_natives::QueueAction([value](mod_natives::NativeInvoker& inv) {
    if (!inv.Invoke(mod_natives::kHorseSetInfiniteFreshnessCheat,
                    {value ? 1u : 0u})) {
      SetStatus("Horse stamina native is not available");
      return;
    }
    SetStatus(value ? "Infinite horse stamina on" : "Infinite horse stamina off");
  });
}

void QueueHealHorse() {
  mod_natives::QueueAction([](mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    const rex::u32 mount = GetHorseHandle(inv, actor);
    if (mount == 0) {
      SetStatus("No horse found for the player");
      return;
    }
    float max_health = 0.0f;
    if (!inv.InvokeFloat(mod_natives::kGetActorMaxHealth, {mount}, max_health) ||
        max_health <= 0.0f) {
      max_health = 100.0f;
    }
    inv.Invoke(mod_natives::kSetActorHealth, {mount, F32(max_health)});
    inv.Invoke(mod_natives::kHorseSetCurrFreshness, {mount, F32(1.0f)});
    RefreshStatsNow(inv, actor);
    SetStatus("Healed horse and refilled its stamina");
  });
}

void QueueSpawnHorse(int horse_index) {
  const HorseEntry entry = kHorseTypes[horse_index];
  mod_natives::QueueAction([entry](mod_natives::NativeInvoker& inv) {
    const rex::u32 actor = GetPlayerActor(inv);
    if (actor == 0) {
      SetStatus("Player actor is not available yet");
      return;
    }
    rex::u32 layout = 0;
    if (!inv.InvokeU32(mod_natives::kGetAmbientLayout, {}, layout) || layout == 0) {
      SetStatus("Ambient layout is not available");
      return;
    }
    const rex::u32 out = inv.ScratchAddress(0x180);
    if (!inv.Invoke(mod_natives::kGetPosition, {actor, out})) {
      SetStatus("Get position native is not available");
      return;
    }
    const float x = inv.ReadScratchFloat(0x180);
    const float y = inv.ReadScratchFloat(0x184);
    const float z = inv.ReadScratchFloat(0x188);
    rex::u32 new_actor = 0;
    if (!inv.InvokeU32(mod_natives::kCreateActorInLayout,
                       {layout, inv.EmptyString(),
                        static_cast<rex::u32>(entry.actor_enum),
                        F32(x + 2.0f), F32(y + 2.0f), F32(z),
                        F32(0.0f), F32(0.0f), F32(0.0f)},
                       new_actor)) {
      SetStatus("Create actor native is not available");
      return;
    }
    if (new_actor == 0) {
      SetStatus("Horse spawn returned no actor");
      return;
    }
    inv.Invoke(mod_natives::kSetActorsHorse, {actor, new_actor});
    RefreshStatsNow(inv, actor);
    char buffer[128];
    std::snprintf(buffer, sizeof(buffer), "Spawned %s near player (0x%08X)",
                  entry.name, new_actor);
    SetStatus(buffer);
  });
}

class ModMenuOverlay final : public rex::ui::DialogBase {
 public:
  bool Draw(ImGuiIO& io) override {
    (void)io;
    const ImGuiViewport* viewport = ImGui::GetMainViewport();
    ImGui::SetNextWindowPos(
        ImVec2(viewport->Pos.x + 60.0f, viewport->Pos.y + 60.0f),
        ImGuiCond_FirstUseEver);
    ImGui::SetNextWindowSize(ImVec2(640.0f, 500.0f), ImGuiCond_FirstUseEver);

    if (!ImGui::Begin("RedemptionRecomp Mod Menu", nullptr,
                      ImGuiWindowFlags_NoCollapse)) {
      ImGui::End();
      return true;
    }

    ImGui::TextUnformatted("Red Dead Redemption mod menu - F5 toggles this window");
    ImGui::Separator();

    ImGui::BeginChild("categories", ImVec2(116.0f, -76.0f),
                      ImGuiChildFlags_Borders);
    for (int i = 0; i < kCategoryCount; ++i) {
      if (ImGui::Selectable(kCategories[i], category_ == i)) category_ = i;
    }
    ImGui::EndChild();

    ImGui::SameLine();
    ImGui::BeginChild("content", ImVec2(0.0f, -76.0f), ImGuiChildFlags_Borders);
    switch (category_) {
      case 0:
        DrawMoney();
        break;
      case 1:
        DrawStats();
        break;
      case 2:
        DrawWeapons();
        break;
      case 3:
        DrawHorses();
        break;
      case 4:
        DrawTextures();
        break;
      case 5:
        DrawDisplay();
        break;
      default:
        DrawSystem();
        break;
    }
    ImGui::EndChild();

    ImGui::Separator();
    const Snapshot snapshot = TakeSnapshot();
    ImGui::TextWrapped("Status: %s", snapshot.status.c_str());
    if (snapshot.has_player) {
      ImGui::Text("Player 0x%08X   HP %.0f / %.0f", snapshot.actor,
                  snapshot.health, snapshot.max_health);
    } else {
      ImGui::TextUnformatted("Player stats: not refreshed yet");
    }
    ImGui::End();
    return true;
  }

  bool WantsExclusiveInput() const override { return true; }

  void OnShow() override { QueueRefresh(); }

 private:
  static constexpr int kCategoryCount = 7;
  static constexpr const char* kCategories[kCategoryCount] = {
      "Money", "Stats", "Weapons", "Horses", "Textures", "Display", "System"};

  void DrawMoney() {
    ImGui::TextUnformatted("Money");
    ImGui::Separator();
    const Snapshot snapshot = TakeSnapshot();
    if (snapshot.has_money) {
      ImGui::Text("Current money: $%d", snapshot.money);
    } else {
      ImGui::TextUnformatted("Current money: not read yet");
    }
    ImGui::TextWrapped(
        "Sets the player's money stat directly and updates the game's money "
        "display and cash alert. Values are limited to $0 - $999,999.");
    ImGui::Spacing();
    if (ImGui::Button("Set $1,000", ImVec2(160.0f, 0.0f))) QueueSetMoney(1000);
    if (ImGui::Button("Set $10,000", ImVec2(160.0f, 0.0f))) QueueSetMoney(10000);
    if (ImGui::Button("Set $100,000", ImVec2(160.0f, 0.0f))) QueueSetMoney(100000);
    ImGui::Spacing();
    ImGui::InputInt("Custom amount", &custom_money_, 100, 1000);
    if (custom_money_ < 0) custom_money_ = 0;
    if (custom_money_ > kMaxMoney) custom_money_ = kMaxMoney;
    if (ImGui::Button("Set custom amount", ImVec2(160.0f, 0.0f))) {
      QueueSetMoney(custom_money_);
    }
  }

  void DrawStats() {
    ImGui::TextUnformatted("Stats");
    ImGui::Separator();
    if (ImGui::Button("Refresh player stats", ImVec2(150.0f, 0.0f))) QueueRefresh();
    ImGui::SameLine();
    if (ImGui::Button("Heal player", ImVec2(150.0f, 0.0f))) QueueHealPlayer();
    ImGui::SameLine();
    if (ImGui::Button("Fill Dead Eye", ImVec2(150.0f, 0.0f))) QueueFillDeadEye();

    ImGui::Spacing();
    if (ImGui::Checkbox("Invulnerable", &invulnerable_)) {
      QueueToggleActorFlag(mod_natives::kSetActorInvulnerability, invulnerable_,
                           "Invulnerable on", "Invulnerable off");
    }
    if (ImGui::Checkbox("Unkillable", &unkillable_)) {
      QueueToggleActorFlag(mod_natives::kSetActorUnkillable, unkillable_,
                           "Unkillable on", "Unkillable off");
    }
    if (ImGui::Checkbox("Infinite Dead Eye", &infinite_deadeye_)) {
      QueueToggleActorFlag(mod_natives::kSetInfiniteDeadeye, infinite_deadeye_,
                           "Infinite Dead Eye on", "Infinite Dead Eye off");
    }

    ImGui::Spacing();
    ImGui::Separator();
    ImGui::TextUnformatted("Honor and fame");
    ImGui::SetNextItemWidth(180.0f);
    ImGui::SliderFloat("Honor value", &honor_value_, -100.0f, 100.0f, "%.0f");
    if (ImGui::Button("Set honor", ImVec2(110.0f, 0.0f))) QueueSetHonor(honor_value_);
    ImGui::SameLine();
    if (ImGui::Button("Hero (+100)", ImVec2(110.0f, 0.0f))) {
      honor_value_ = 100.0f;
      QueueSetHonor(100.0f);
    }
    ImGui::SameLine();
    if (ImGui::Button("Outlaw (-100)", ImVec2(120.0f, 0.0f))) {
      honor_value_ = -100.0f;
      QueueSetHonor(-100.0f);
    }

    ImGui::SetNextItemWidth(180.0f);
    ImGui::InputFloat("Fame value", &fame_value_, 100.0f, 1000.0f, "%.0f");
    if (fame_value_ < 0.0f) fame_value_ = 0.0f;
    if (fame_value_ > 10000.0f) fame_value_ = 10000.0f;
    if (ImGui::Button("Set fame", ImVec2(110.0f, 0.0f))) QueueSetFame(fame_value_);
    ImGui::SameLine();
    if (ImGui::Button("Fame 1,000", ImVec2(110.0f, 0.0f))) {
      fame_value_ = 1000.0f;
      QueueSetFame(1000.0f);
    }
    ImGui::SameLine();
    if (ImGui::Button("Fame 10,000", ImVec2(120.0f, 0.0f))) {
      fame_value_ = 10000.0f;
      QueueSetFame(10000.0f);
    }
  }

  void DrawWeapons() {
    ImGui::TextUnformatted("Weapons");
    ImGui::Separator();
    ImGui::SetNextItemWidth(240.0f);
    if (ImGui::BeginCombo("Weapon", kWeapons[weapon_index_].name)) {
      for (int i = 0; i < kWeaponCount; ++i) {
        if (ImGui::Selectable(kWeapons[i].name, i == weapon_index_)) {
          weapon_index_ = i;
        }
      }
      ImGui::EndCombo();
    }
    if (ImGui::Button("Give selected weapon (+200 ammo)",
                      ImVec2(260.0f, 0.0f))) {
      QueueGiveWeapon(weapon_index_, kWeapons[weapon_index_].name);
    }

    ImGui::Spacing();
    static constexpr int kStarter[] = {4, 9, 16, 21, 22};
    if (ImGui::Button("Give starter kit", ImVec2(180.0f, 0.0f))) {
      QueueGiveWeaponSet(kStarter, static_cast<int>(std::size(kStarter)),
                         "Starter kit");
    }
    ImGui::SameLine();
    if (ImGui::Button("Give all weapons", ImVec2(180.0f, 0.0f))) {
      int all[kWeaponCount];
      for (int i = 0; i < kWeaponCount; ++i) all[i] = i;
      QueueGiveWeaponSet(all, kWeaponCount, "All weapons");
    }
    ImGui::Spacing();
    ImGui::TextWrapped(
        "Each weapon is given with 200 ammo. Give all covers the 26 story "
        "weapons in the table.");
  }

  void DrawHorses() {
    ImGui::TextUnformatted("Horses");
    ImGui::Separator();
    if (ImGui::Button("Refresh player stats", ImVec2(180.0f, 0.0f))) QueueRefresh();
    ImGui::SameLine();
    if (ImGui::Button("Heal horse + stamina", ImVec2(190.0f, 0.0f))) QueueHealHorse();
    ImGui::Spacing();
    if (ImGui::Checkbox("Infinite horse stamina (cheat)", &infinite_horse_stamina_)) {
      QueueHorseToggle(infinite_horse_stamina_);
    }
    ImGui::Spacing();
    ImGui::Separator();
    ImGui::TextUnformatted("Spawn horse near player (experimental)");
    ImGui::SetNextItemWidth(220.0f);
    if (ImGui::BeginCombo("Horse type", kHorseTypes[horse_type_index_].name)) {
      for (int i = 0; i < kHorseTypeCount; ++i) {
        if (ImGui::Selectable(kHorseTypes[i].name, i == horse_type_index_)) {
          horse_type_index_ = i;
        }
      }
      ImGui::EndCombo();
    }
    if (ImGui::Button("Spawn horse", ImVec2(180.0f, 0.0f))) {
      QueueSpawnHorse(horse_type_index_);
    }
    ImGui::Spacing();
    ImGui::TextWrapped(
        "Heal uses the player's most recent, owned or mounted horse. Spawn uses "
        "CREATE_ACTOR_IN_LAYOUT near the player and assigns the new horse to "
        "the player.");
  }

  void DrawTextures() {
    ImGui::TextUnformatted("Textures");
    ImGui::Separator();
    rex::ISettingsRegistry& registry = REX_SETTINGS();
    if (!registry.Find("gpu.xenos.hd_textures")) {
      ImGui::TextWrapped(
          "The HD textures setting is not ready yet. Reopen this menu after the "
          "graphics module has started.");
      return;
    }
    auto toggle = [&registry](const char* name, const char* label, const char* on_message,
                              const char* off_message, const char* error_prefix) {
      const auto setting = registry.Find(name);
      if (!setting) {
        return false;
      }
      bool enabled = (*setting)->GetText() == "true";
      if (ImGui::Checkbox(label, &enabled)) {
        if (auto status = registry.SetText(name, enabled ? "true" : "false"); !status) {
          SetStatus(std::string(error_prefix) + status.error().message);
        } else {
          SetStatus(enabled ? on_message : off_message);
        }
      }
      return (*setting)->GetText() == "true";
    };
    auto show_folder = [](const char* path_label, const char* status_label,
                          const std::string& setting_path) {
      std::filesystem::path dir = setting_path;
      if (dir.is_relative()) {
        dir = GetExecutableDirectory() / dir;
      }
      std::error_code ec;
      const bool exists = std::filesystem::is_directory(dir, ec);
      ImGui::TextWrapped("%s: %s", path_label, dir.string().c_str());
      ImGui::Text("%s: %s", status_label, exists ? "found" : "not found");
    };
    auto setting_text = [&registry](const char* name, const char* fallback) {
      const auto setting = registry.Find(name);
      return std::string(setting ? (*setting)->GetText() : fallback);
    };

    const bool hd_enabled =
        toggle("gpu.xenos.hd_textures", "HD textures (optional)",
               "HD textures on for textures loaded from now on", "HD textures off",
               "Could not change HD textures: ");
    ImGui::Text("HD textures: %s", hd_enabled ? "On" : "Off (default)");
    show_folder("Folder", "HD texture folder",
                setting_text("gpu.xenos.hd_textures_path", "textures/hd"));

    if (registry.Find("gpu.xenos.hd_textures_dump")) {
      const bool dump_enabled =
          toggle("gpu.xenos.hd_textures_dump", "Dump title textures (optional)",
                 "Texture dump on for textures loaded from now on", "Texture dump off",
                 "Could not change texture dump: ");
      ImGui::Text("Texture dump: %s", dump_enabled ? "On" : "Off (default)");
      show_folder("Dump folder", "Texture dump folder",
                  setting_text("gpu.xenos.hd_textures_dump_path", "textures/dump"));
    }

    ImGui::Spacing();
    ImGui::TextWrapped(
        "HD textures and texture dump are optional and off by default. The game runs normally "
        "without them. With HD textures on, an HD .dds file replaces a texture only when it "
        "matches. To find texture hashes and the original images, turn on Texture dump and "
        "restart: the game writes <hash>.dds files to the dump folder. Changes apply to "
        "textures loaded after the toggle. You can also use --gpu.xenos.hd_textures=true or "
        "the F4 settings overlay.");
  }

  void DrawDisplay() {
    ImGui::TextUnformatted("Display");
    ImGui::Separator();
    rex::ISettingsRegistry& registry = REX_SETTINGS();

    const auto vsync_setting = registry.Find("gpu.vsync");
    if (vsync_setting) {
      bool vsync = (*vsync_setting)->GetText() == "true";
      if (ImGui::Checkbox("VSync", &vsync)) {
        if (auto status = registry.SetText("gpu.vsync", vsync ? "true" : "false"); !status) {
          SetStatus(std::string("Could not change VSync: ") + status.error().message);
        } else {
          SetDisplayStatus(vsync ? "VSync on" : "VSync off (tearing allowed)");
        }
      }
      ImGui::Text("VSync: %s", (*vsync_setting)->GetText() == "true" ? "On (default)" : "Off");
    } else {
      ImGui::TextWrapped(
          "The VSync setting is not ready yet. Reopen this menu after the "
          "graphics module has started.");
    }

    ImGui::Spacing();
    auto& unlock_setting = GetModMenuSettings().fps_unlock;
    bool unlock = unlock_setting.Get();
    if (ImGui::Checkbox("Unlock FPS limit (experimental)", &unlock)) {
      if (auto status = unlock_setting.Set(unlock); !status) {
        SetStatus(std::string("Could not change FPS unlock: ") + status.error().message);
      } else {
        SetDisplayStatus(unlock ? "FPS limit unlocked (turn VSync off to exceed 60 FPS)"
                                : "FPS limit locked to 60 FPS");
      }
    }
    ImGui::Text("FPS unlock: %s", unlock ? "On" : "Off (default 60 FPS target)");

    ImGui::Spacing();
    const auto limit_setting = registry.Find("gpu.frame_limit");
    if (limit_setting) {
      if (!fps_cap_loaded_) {
        fps_cap_ = std::strtod((*limit_setting)->GetText().c_str(), nullptr);
        fps_cap_loaded_ = true;
      }
      ImGui::SetNextItemWidth(160.0f);
      ImGui::InputDouble("FPS cap (0 = off)", &fps_cap_, 0.0, 0.0, "%.0f");
      if (fps_cap_ < 0.0) fps_cap_ = 0.0;
      if (fps_cap_ > 1000.0) fps_cap_ = 1000.0;
      if (ImGui::Button("Apply FPS cap", ImVec2(160.0f, 0.0f))) {
        char buffer[32];
        std::snprintf(buffer, sizeof(buffer), "%.0f", fps_cap_);
        if (auto status = registry.SetText("gpu.frame_limit", buffer); !status) {
          SetStatus(std::string("Could not set FPS cap: ") + status.error().message);
        } else {
          char message[64];
          if (fps_cap_ > 0.0) {
            std::snprintf(message, sizeof(message), "FPS cap set to %.0f", fps_cap_);
          } else {
            std::snprintf(message, sizeof(message), "FPS cap off (no host limit)");
          }
          SetDisplayStatus(message);
        }
      }
      ImGui::Text("Host FPS cap: %s", (*limit_setting)->GetText().c_str());
    }

    ImGui::Spacing();
    ImGui::TextWrapped(
        "VSync on waits for vertical blank. VSync off allows tearing and variable "
        "refresh rate. The default 60 FPS mode stays on. Unlock FPS limit also skips "
        "the game's frame wait loop (the second part of the community Unlock FPS "
        "patch), so frames can go above 60 FPS when VSync is off. The host FPS cap "
        "limits presents on top of these settings; 0 means no host limit. These "
        "settings save automatically and load on the next launch.");
  }

  void DrawSystem() {
    ImGui::TextUnformatted("System");
    ImGui::Separator();
    if (ImGui::Button("Refresh player stats", ImVec2(180.0f, 0.0f))) QueueRefresh();
    ImGui::Spacing();
    const mod_natives::BridgeStatus bridge = mod_natives::GetBridgeStatus();
    ImGui::Text("Native handlers: %d / %d", bridge.found, bridge.total);
    ImGui::Text("Native scan: %s", bridge.scanned ? "done" : "not run yet");
    ImGui::Text("Guest scratch: %s", bridge.scratch_ready ? "ready" : "not ready");
    ImGui::Text("Queued actions: %zu", bridge.pending);
    ImGui::Spacing();
    ImGui::TextWrapped(
        "Actions run on the game thread through the RDR1 native bridge. "
        "The menu holds game input while it is open. Press F5 to close it.");
  }

  int category_ = 0;
  int custom_money_ = 5000;
  int weapon_index_ = 9;
  int horse_type_index_ = 0;
  float honor_value_ = 100.0f;
  float fame_value_ = 1000.0f;
  double fps_cap_ = 0.0;
  bool fps_cap_loaded_ = false;
  bool invulnerable_ = false;
  bool unkillable_ = false;
  bool infinite_deadeye_ = false;
  bool infinite_horse_stamina_ = false;
};

std::unique_ptr<rex::ui::IDialog> CreateModMenu(rex::ui::IUISystem&) {
  return std::make_unique<ModMenuOverlay>();
}

}  // namespace

namespace mod_menu {
rex::Result<void> RegisterModMenuSettings(rex::SettingsRegistry& registry) {
  return registry.Register(GetModMenuSettings());
}
bool GetFpsUnlockEnabled() {
  return GetModMenuSettings().fps_unlock.Get();
}
}  // namespace mod_menu

rex::Result<void> RegisterModMenu(rex::ui::IUISystem& ui) {
  static constexpr rex::ui::OverlayConfig kOverlays[] = {
      {"mod_menu", {rex::VirtualKey::kF5}, &CreateModMenu},
  };
  return ui.AddOverlays(kOverlays);
}
