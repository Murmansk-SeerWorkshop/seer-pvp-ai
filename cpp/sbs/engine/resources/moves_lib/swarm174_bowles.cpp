// 霆辉烬天野。2460 先转移，再看自身全部异常；紧随其后的 2332 才清除并锁切。
#include "common.h"

namespace {
EffectResult transfer2460(BattleContext* c,const EffectArgs& a) {
    const int s=a.int_args[0], t=1-s;
    // 与 2165 一样，转移不重新掷抗性或重新抽时长。
    std::vector<std::pair<int,int>> moved;
    for(int id=0;id<kOfficialAbnormalStatusSlotCount;++id){
        if(!g_core->has_active_anomaly(c,t,id))continue;
        const int left=g_core->get_abnormal_status_end_round(c,t,id)-c->roundCount;
        if(left>0)moved.emplace_back(id,left);
    }
    if(!moved.empty()){
        g_core->dispel_active_anomalies(c,t);
        for(auto [id,left]:moved)g_core->apply_anomaly_raw(c,s,id,left,s);
    }
    bool seal=false, doubleRed=false;
    for(int id=0;id<kOfficialAbnormalStatusSlotCount;++id){
        if(!g_core->has_active_anomaly(c,s,id))continue;
        const auto kind=abnormal_status_kind(id);
        const bool both=is_subsidiary_abnormal_status(AbnormalStatusId(id));
        seal|=both||kind==AbnormalStatusKind::Control;
        doubleRed|=both||kind==AbnormalStatusKind::Debuff;
    }
    // 命中效果失效按被攻击方查询，挂在施放者上；被封的攻击仍保留红伤。
    if(seal)for(bool attr:{false,true})
        c->rule_center_.grant_hit_invalid(s,c->on_stage[s],2460,int(HitInvalidMode::kEffectsOnly),
            0,attr,EffectScope::ON_STAGE,c->round_effect_valid_id[s],1,c->round_effect_start_round(s,1));
    if(doubleRed)amp_extra(c,s,100);
    return EffectResult::kOk;
}
}
SKILL_EFFECT(2460,transfer2460)
