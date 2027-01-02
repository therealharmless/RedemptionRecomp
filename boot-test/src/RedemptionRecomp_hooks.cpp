// RedemptionRecomp - ReXGlue Recompiled Project

#include <rex/logging/log_category.h>
#include <rex/ppc/midasm.h>

#include "generated/default/RedemptionRecomp_funcs.h"
#include "mod_menu.h"
#include "mod_natives.h"

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <thread>
#endif

// First project hook: log guest entry (0x823D97F0) and run the original code.
REX_EXTERN(__imp__xstart);
REX_HOOK_RAW(xstart) {
  REXLOG_INFO("RedemptionRecomp: xstart hook entered");
  mod_natives::SetGuestBase(base);
  __imp__xstart(ctx, base);
}

// The swap target selection at 0x82C1F5BC uses `li r11,2` for the game's
// 30 FPS mode. Its 60 FPS mode uses `li r11,1` (the same change as the
// community Unlock FPS patch, byte 0x82C1F5BF). Set r11 to 1 after the
// instruction so the game runs at 60 FPS with its normal time step.
// The same per-present hook pumps queued mod menu actions on the guest thread.
REX_MIDASM_HOOK(SetSwapTarget60, (PPCContext& ctx, PPCRegister& r11)) {
  if (r11.u32 == 2) {
    r11.u64 = 1;
  }
  mod_natives::PumpGuestActions(ctx);
}
REX_MIDASM_AT(SetSwapTarget60, 0x82C1F5BC, after, ctx, r11);

// The community Unlock FPS patch also replaces the `beq cr6,0x823c5798` at
// 0x823C5784 with `b 0x823C57CC`. That skips every KeDelayExecutionThread wait
// in sub_823C5768, which unlocks framerates above 60 FPS when VSync is off.
// Skipping Sleep(0) on every guest thread also makes the input polling thread
// spin and post SDL_PumpEvents tasks faster than the UI thread can drain them,
// which starves overlay input. Skip only the game's 15 ms frame-limiter sleep
// call in sub_823569C8 (return address 0x82356C04); other threads keep their
// Sleep(0) yields.
REX_MIDASM_BRANCH(FpsUnlockSkipFrameWait, (PPCContext& ctx)) {
  if (!mod_menu::GetFpsUnlockEnabled()) {
    return false;
  }
  return (ctx.lr & 0xFFFFFFFFu) == 0x82356C04u;
}
REX_MIDASM_AT(FpsUnlockSkipFrameWait, 0x823C5784, before, 0x823C57CC, ctx);

// Capture the main script stat arrays from SAVE_MANAGER_REGISTER_STATS
// (0x82425820): arg0 is &Global_34581[0], the float stat array where stat 0 is
// the player's money, and arg1 is &Global_35278[0], the stat metadata array.
REX_MIDASM_HOOK(CaptureStatArrays, (PPCRegister& r3)) {
  mod_natives::CaptureStatsFromNativeContext(r3.u32);
}
REX_MIDASM_AT(CaptureStatArrays, 0x82425820, before, r3);

// Wait loops such as sub_82C24CD0 poll by calling sub_82C1B988, which returns
// nonzero while the target is not reached. Sleep briefly between polls instead
// of busy-spinning. The stop check lets a closing title end the wait quickly.
REX_EXTERN(__imp__sub_82C1B988);
REX_HOOK_RAW(sub_82C1B988) {
  if (ctx.stop_requested && ctx.stop_requested->load(std::memory_order_acquire)) {
    throw rex::ThreadStop{};
  }
  __imp__sub_82C1B988(ctx, base);
  if (ctx.r3.u32 == 0) return;
#ifdef _WIN32
  // One timer per thread, closed when the thread exits. A 250 us due time wakes
  // on the system's 0.5 ms high-resolution timer tick.
  struct PollTimer {
    HANDLE handle = CreateWaitableTimerExW(
        nullptr, nullptr, 0x2 /* CREATE_WAITABLE_TIMER_HIGH_RESOLUTION */,
        SYNCHRONIZE | TIMER_MODIFY_STATE);
    ~PollTimer() {
      if (handle) CloseHandle(handle);
    }
  };
  static thread_local PollTimer timer;
  if (timer.handle) {
    LARGE_INTEGER due;
    due.QuadPart = -2500;
    if (SetWaitableTimer(timer.handle, &due, 0, nullptr, nullptr, FALSE)) {
      WaitForSingleObject(timer.handle, INFINITE);
      return;
    }
  }
  Sleep(1);
#else
  std::this_thread::yield();
#endif
}
