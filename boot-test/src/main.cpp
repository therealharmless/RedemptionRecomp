// RedemptionRecomp - ReXGlue Recompiled Project

#include <rex/app/title_app.h>

#include "generated/default/RedemptionRecomp_init.h"
#include "mod_menu.h"

class RedemptionrecompApp : public rex::app::TitleApp {
 public:
  RedemptionrecompApp() : TitleApp("RedemptionRecomp", GetRecompiledModule()) {}

  rex::Result<void> OnConfigure(rex::SettingsRegistry& settings) override {
    if (auto status = mod_menu::RegisterModMenuSettings(settings); !status) {
      return status;
    }
    return TitleApp::OnConfigure(settings);
  }

  rex::Result<void> OnInit() override { return RegisterModMenu(GetUI()); }
};

REX_TITLE_APP(RedemptionrecompApp)
