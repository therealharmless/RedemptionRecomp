// RedemptionRecomp - Native bridge for the mod menu.
//
// Native handlers live in a guest heap table as {hash, handler} pairs. This
// bridge resolves the hashes the menu needs and invokes their handlers on the
// guest thread while a valid PPC thread context is bound.

#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <functional>
#include <initializer_list>

#include <rex/ppc/context.h>
#include <rex/types.h>

namespace rex::kernel {
class TitleRuntime;
}  // namespace rex::kernel

namespace mod_natives {

// Native hashes for Red Dead Redemption (Xbox 360, Title Update 9).
inline constexpr rex::u32 kGetPlayerActor = 0xE8CFDD53;
inline constexpr rex::u32 kSetPlayerCurrentHonor = 0x4D918005;
inline constexpr rex::u32 kSetPlayerCurrentNotoriety = 0x4B0D6152;
inline constexpr rex::u32 kUiSetMoney = 0xF71BD93A;
inline constexpr rex::u32 kPrintMoney = 0x51948EA6;
inline constexpr rex::u32 kSetActorHealth = 0xFA090024;
inline constexpr rex::u32 kGetActorHealth = 0xF246F15D;
inline constexpr rex::u32 kGetActorMaxHealth = 0xB69A84AF;
inline constexpr rex::u32 kSetActorInvulnerability = 0xE38EF526;
inline constexpr rex::u32 kSetActorUnkillable = 0x0D9A35F6;
inline constexpr rex::u32 kSetInfiniteDeadeye = 0x0C0BC04E;
inline constexpr rex::u32 kSetPlayerDeadeyePoints = 0x50D8C840;
inline constexpr rex::u32 kGiveWeaponToActor = 0x6AA0EAF2;
inline constexpr rex::u32 kGetActorsHorse = 0x8DDE894F;
inline constexpr rex::u32 kSetActorsHorse = 0xCFFDF09D;
inline constexpr rex::u32 kGetMostRecentMount = 0x708E450F;
inline constexpr rex::u32 kGetMount = 0xDD31EC4E;
inline constexpr rex::u32 kHorseSetCurrFreshness = 0xF3976D70;
inline constexpr rex::u32 kHorseGetCurrFreshness = 0xB8665D8A;
inline constexpr rex::u32 kHorseSetInfiniteFreshnessCheat = 0xB731EB45;
inline constexpr rex::u32 kGetAmbientLayout = 0xB52A3D48;
inline constexpr rex::u32 kGetPosition = 0x99BD9D6F;
inline constexpr rex::u32 kCreateActorInLayout = 0x8D67F397;

// Stores a float argument as its 32-bit bit pattern for a native call.
inline rex::u32 F32(float value) {
  rex::u32 bits = 0;
  std::memcpy(&bits, &value, sizeof(bits));
  return bits;
}

struct BridgeStatus {
  int found = 0;
  int total = 0;
  bool scanned = false;
  bool scratch_ready = false;
  std::size_t pending = 0;
};

class NativeInvoker {
 public:
  // Calls a native handler. Returns false when the handler is missing or the
  // native could not be invoked.
  bool Invoke(rex::u32 hash, std::initializer_list<rex::u32> args) const;
  bool InvokeU32(rex::u32 hash, std::initializer_list<rex::u32> args,
                 rex::u32& out) const;
  bool InvokeFloat(rex::u32 hash, std::initializer_list<rex::u32> args,
                   float& out) const;

  // Guest scratch page (4 KiB) for output pointers and empty strings.
  rex::u32 ScratchAddress(rex::u32 offset) const;
  float ReadScratchFloat(rex::u32 offset) const;
  rex::u32 EmptyString() const;
  // Copies a null-terminated string to the scratch page at offset and returns
  // its guest address. Offsets at or above 0x320 are not cleared by calls.
  rex::u32 WriteString(rex::u32 offset, const char* text) const;

 private:
  friend void PumpGuestActions(PPCContext& ctx);

  NativeInvoker(PPCContext& ctx, rex::u8* base,
                rex::kernel::TitleRuntime* runtime, rex::u32 scratch_addr,
                rex::u8* scratch_host);

  bool CallInternal(rex::u32 hash, const rex::u32* args, std::size_t count,
                    rex::u32* ret_out) const;
  rex::u32 FindHandler(rex::u32 hash) const;

  PPCContext& ctx_;
  rex::u8* base_ = nullptr;
  rex::kernel::TitleRuntime* runtime_ = nullptr;
  rex::u32 scratch_addr_ = 0;
  rex::u8* scratch_host_ = nullptr;
  bool valid_ = false;
};

using Action = std::function<void(NativeInvoker&)>;

// Captures the main script stat arrays from the SAVE_MANAGER_REGISTER_STATS
// native context (handler 0x82425820). Arg0 is &Global_34581[0], the float stat
// array where stat 0 is the player's money. Arg1 is &Global_35278[0], the stat
// metadata array. Must be called on the guest thread.
void CaptureStatsFromNativeContext(rex::u32 native_ctx);

// Reads or writes the money stat (stat 0 of the captured array). Return false
// until the stat array is captured. Must be called on the guest thread.
bool ReadMoneyStat(float& out);
bool WriteMoneyStat(float value);

// Guest address of the stat metadata array captured with the stat array.
rex::u32 StatsMeta();

// Stores the guest membase captured at title entry (xstart hook).
void SetGuestBase(rex::u8* base);

// Runs queued actions on the calling guest thread. Must be called from a guest
// context with a valid stack. Does nothing when the queue is empty.
void PumpGuestActions(PPCContext& ctx);

// Queues an action from the UI thread. It runs on the next guest present frame.
void QueueAction(Action action);

BridgeStatus GetBridgeStatus();

}  // namespace mod_natives
