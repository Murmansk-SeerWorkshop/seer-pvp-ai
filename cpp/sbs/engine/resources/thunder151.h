#pragma once


namespace thunder151 {
constexpr int soul=2579, bolt=605, fine=606;
enum Key { Charges=2579001, Spent, LastBolt, Sources, Half, Rider, Fifth, Used,
           Cancel, Pending, Installed, Ready, Extra, Window, CritSources, Loaded };
// 2635 取消成功后，必暴转给下一次攻击。Extra 只记一份，值同时说明来源。
constexpr int plainCrit=1, fromBolt=2;
inline int count(const ElfPet& pet,int key){
    for(const auto& m:pet.marks)if(m.id==key)return m.count;
    return 0;
}
inline bool add(ElfPet& p,int key,int n){
    int cap=key==bolt?6:3;
    int value=count(p,key)+n;
    if(value>0)add_mark(p.marks,key,key==bolt?"狂怒之雷":"鸣銮之罚",std::min(cap,value));
    else remove_mark(p.marks,key);
    return value>cap;
}
inline int read(ElfPet& p,int key){
    auto& mem=p.on_stage_storage;
    auto i=mem.find(key);
    return i==mem.end()?0:any_int_or(i->second);
}
inline void pink(BattleContext* c,int s,int n){
    if(n>0)g_core->deal_pink_damage(c,1-s,n,DamageKind::PERCENT_VALUE,s);
}
}
