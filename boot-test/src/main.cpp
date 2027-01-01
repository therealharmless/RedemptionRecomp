// RedemptionRecomp - ReXGlue Recompiled Project

#include <rex/app/title_app.h>

#include "generated/default/RedemptionRecomp_init.h"
#include "mod_menu.h"

class RedemptionrecompApp : public rex::app::TitleApp {
 public:
  RedemptionrecompApp() : TitleApp("RedemptionRecomp", GetRecompiledModule()) {}

  rex::Result<void> OnInit() override { return RegisterModMenu(GetUI()); }
};

REX_TITLE_APP(RedemptionrecompApp)
