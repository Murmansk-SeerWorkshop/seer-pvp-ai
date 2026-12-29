#pragma once

#include <entities/elf-pet.h>
namespace next_anomaly {
struct Conversion {
    int to;
    int duration;
    int recordKey;
};
constexpr int ticket=66215701;
inline void arm(ElfPet& pet,int to,int duration,int recordKey){
    pet.on_stage_storage[ticket]=Conversion{to,duration,recordKey};
}
inline int consume(ElfPet& pet,int incoming,int& duration,int normal){
    auto& bag=pet.on_stage_storage;
    auto it=bag.find(ticket);
    if(it==bag.end())return normal;
    auto* rule=std::any_cast<Conversion>(&it->second);
    if(!rule)return normal;
    int result=rule->to;
    duration=rule->duration;
    bag[rule->recordKey]=incoming+1; // 0 is paralysis
    bag.erase(it);
    return result;
}
}
