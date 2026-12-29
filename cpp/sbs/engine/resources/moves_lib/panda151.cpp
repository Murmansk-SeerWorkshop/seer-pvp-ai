// 29525，effect_info 2622/2623。技能 info 分别写物理攻击、属性攻击。
#include "use_window.h"
namespace {
EffectResult apply151(BattleContext* c,const EffectArgs& a){
    auto v=a.int_args;
    int s=v[0];
    if(!executed_skill_this_round(c,s))return EffectResult::kOk;
    int type=c->ws.skill_type_view[s];
    if((v[1]==3&&type==int(SkillType::Physical))||(v[1]==4&&type==int(SkillType::Attribute)))
        for(int i=0;i<6;++i){
            if(v[3]==2622)g_core->stat_drop(c,1-s,i,v[2],s);
            else g_core->stat_change(c,s,i,v[2]);
        }
    return EffectResult::kOk;
}
EffectResult window151(BattleContext* c,const EffectArgs& a,int id){
    auto v=a.int_args;
    for(auto st:{State::BATTLE_FIRST_AFTER_ACTION,State::BATTLE_SECOND_AFTER_ACTION})
        register_window_from_now(c,st,v[0],id,v[2],{v[0],v[3],v[4],id},apply151);
    return EffectResult::kOk;
}
EffectResult lower151(BattleContext* c,const EffectArgs& a){return window151(c,a,2622);}
EffectResult raise151(BattleContext* c,const EffectArgs& a){return window151(c,a,2623);}
}
SKILL_EFFECT(2622,lower151)
SKILL_EFFECT(2623,raise151)
