// RedemptionRecomp - ReXGlue Recompiled Project

#include <rex/app/title_app.h>

#include "generated/default/RedemptionRecomp_init.h"

class RedemptionrecompApp : public rex::app::TitleApp {
 public:
  RedemptionrecompApp() : TitleApp("RedemptionRecomp", GetRecompiledModule()) {}
};

REX_TITLE_APP(RedemptionrecompApp)
