// RedemptionRecomp - ReXGlue Recompiled Project

#include <rex/logging/log_category.h>

#include "generated/default/RedemptionRecomp_funcs.h"

// First project hook: log guest entry (0x823D97F0) and run the original code.
REX_EXTERN(__imp__xstart);
REX_HOOK_RAW(xstart) {
  REXLOG_INFO("RedemptionRecomp: xstart hook entered");
  __imp__xstart(ctx, base);
}
