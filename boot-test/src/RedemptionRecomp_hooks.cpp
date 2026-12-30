// RedemptionRecomp - ReXGlue Recompiled Project

#include <rex/logging/log_category.h>
#include <rex/ppc/midasm.h>

#include "generated/default/RedemptionRecomp_funcs.h"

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
  __imp__xstart(ctx, base);
}

// The swap target selection at 0x82C1F5BC uses `li r11,2` for the game's
// 30 FPS mode. Its 60 FPS mode uses `li r11,1` (the same change as the
// community Unlock FPS patch, byte 0x82C1F5BF). Set r11 to 1 after the
// instruction so the game runs at 60 FPS with its normal time step.
REX_MIDASM_HOOK(SetSwapTarget60, (PPCRegister& r11)) {
  if (r11.u32 == 2) {
    r11.u64 = 1;
  }
}
REX_MIDASM_AT(SetSwapTarget60, 0x82C1F5BC, after, r11);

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
