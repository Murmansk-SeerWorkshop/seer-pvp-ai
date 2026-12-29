#pragma once

namespace blade16 {
constexpr int form=2116001, until=2116002, last=2116003;
inline bool fierce(BattleContext* c,int s){
    auto& v=c->getPet(s).soulmark_storage;
    return v.contains(until)&&any_int_or(v[until])>=c->roundCount;
}
}
