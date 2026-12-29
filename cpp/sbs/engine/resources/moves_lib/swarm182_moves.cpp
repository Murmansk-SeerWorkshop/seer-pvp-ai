// 官库 103、214、507、508。邪龙之噬及龙鳞由招式发放，1162 监听出招和受击。
// 两个插件只共享同一机制的三个字段，未向对方公开未消耗层数。
#include "limited_skill.h"
namespace {
using C=BattleContext;
using R=EffectResult;
constexpr int bite=1820001, scales=1820002, pierce=1820003;
void attach(C* ctx,int s,int n){
    auto& left=ctx->getPet(s).on_stage_storage[bite];
    left=std::min(2,any_int_or(left)+n);
}
R gain(C* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(ctx && a.int_count>=3,1330,a,"需要道数");
    attach(ctx,a.int_args[0],a.int_args[2]);
    return R::kOk;
}
R watchAttack(C* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(ctx && a.int_count>=4,1329,a,"需要回合数和道数");
    int s=a.int_args[0],n=a.int_args[3];
    limited_skill::during(ctx,s,1329,EventType::EVENT_SKILL_USED,a.int_args[2],
        [s,n](C* b,const BattleEvent& e){
            if(e.actor==1-s && !e.used_attribute)attach(b,s,n);
        });
    return R::kOk;
}
R convert(C* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(ctx && a.int_count>=2,2462,a,"需要施放者");
    auto& p=ctx->getPet(a.int_args[0]);
    int n=any_int_or(p.on_stage_storage[bite]);
    p.on_stage_storage.erase(bite);
    int held=any_int_or(p.soulmark_storage[scales]);
    for(int color:{1,2,4})if(n>0 && !(held&color)){held|=color;--n;}
    p.soulmark_storage[scales]=held;
    p.on_stage_storage[pierce]=25*((held&1)+((held>>1)&1)+((held>>2)&1));
    return R::kOk;
}
// 与 570 同为可穿的次免。火系不挡当击，实际使用后注销，后续非火系也不挡。
R guard(C* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(ctx && a.int_count>=4,2239,a,"需要次数和系别");
    int s=a.int_args[0],element=a.int_args[3];
    auto match=[element](C* b,int t){
        int k=b->roundChoice[t][1];
        return k>=0 && k<5 && b->getPet(t).skills[k].element[0]==element;
    };
    int ticket=ctx->rule_center_.grant_seal(s,ctx->on_stage[s],2239,1-s,SealKind::SEAL_ATTACK,
        a.int_args[2],0,true,EffectScope::ON_STAGE,
        [match](C* b,int t,int,bool){return !match(b,t);});
    limited_skill::watch(ctx,s,2239,EventType::EVENT_SKILL_USED,WatcherScope::ON_STAGE,0,
        [s,ticket,match](C* b,const BattleEvent& e){
            if(e.actor!=1-s || e.used_attribute || !match(b,e.actor))return false;
            b->rule_center_.revoke(ticket);
            return true;
        });
    return R::kOk;
}
}
SKILL_EFFECT(1330,gain)
SKILL_EFFECT(1329,watchAttack)
SKILL_EFFECT(2462,convert)
SKILL_EFFECT(2239,guard)
