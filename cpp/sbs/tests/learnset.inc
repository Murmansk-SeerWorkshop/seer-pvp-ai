// Diagnostic on the pinned SeerAPI manifest. This harness can isolate each
// move. The text worker only accepts catalogued moves and owned icons.
// A mark/skill cross-product is a stress check and may include generations
// that cannot be equipped together. A legal cast is not evidence of accuracy.
namespace learnset {
using Key = std::array<int,3>;
constexpr char digest[] = "c30729fbd6a433363b9f0a946865efa0f5a5813796c7d3b128f47ee0621716c7";

// Equip the actual common trait before entry so 2569 has a legal target.
void instant_kill_trait(ElfPet& p) {
    auto record=official_data::OfficialDataStore::instance().repository().load_common_trait(1027);
    require(record && record->effect_id==32,"instant kill common trait");
    p.commonTrait={record->id, record->effect_id, record->description,
                   record->star_level, record->intro, record->args};
}

int sweep(const Roster& pool,const fs::path& manifest) {
    std::ifstream input(manifest,std::ios::binary);
    const auto rows=Json::parse(pinned_input(input,1444604,digest));
    require(rows.size()==242 && pool.report().at("eligible").size()==242, "not the current union");
    auto& repo=official_data::OfficialDataStore::instance().repository();
    std::set<Key> requested,cast,hit;
    std::set<std::pair<int,int>> moves,icons,used_moves,used_marks;
    std::set<std::pair<int,int>> absent_marks;
    std::set<std::pair<int,int>> absent_effects;
    int runs=0,locked=0,unavailable=0,setups=0;
    Json errors=Json::array();
    for (const auto& unit: rows) {
        const int uid=unit.at("id");
        const auto& marks=unit.at("souls");
        auto records=repo.load_soul_mark_displays_by_monster(uid);
        require(!marks.empty(),"missing mark");
        for (const auto& mark: marks) {
            const int icon=mark.at("id"), eid=mark.at("eid");
            const auto record=std::ranges::find_if(records,[&](const auto& x){return x.icon_id==icon;});
            if (icon) {
                require(record!=records.end() && record->effect_id==eid &&
                    (record->args.empty() && mark.at("args").is_null() || mark.at("args")==record->args),
                    "mark argument drift " + std::to_string(uid) + "/" + std::to_string(icon));
                icons.insert({uid,icon});
            }
            for (const auto& row: unit.at("moves")) {
                const int move=row.at("id");
                const Key key{uid,icon,move};
                requested.insert(key);
                moves.insert({uid,move});
                // A second seed can distinguish a miss from an action lock.
                // Exercise special prerequisites through real actions. Only
                // the controlled opponent's bar and HP are arranged here.
                for (unsigned seed : {991u,17u,7u,13u,42u,53u,73u,97u,113u,149u,251u,397u,
                                      613u,797u,1019u,3467u,4613u,9409u,31201u,42007u}) {
                    ++runs;
                    try {
                        int slot=row.at("fifth") == true ? 4 : 0;
                        Trial b(pool,uid,neutral_id,neutral_id,seed,[&](ElfPet& p) {
                            if (icon && (p.soulMark.id!=eid || p.soulMark.args.owned_int_args!=record->args)) {
                                p.soulMark=SoulMark(eid,"previous","",EffectArgs(record->args));
                                p.soulMark.kind_tags=record->kind_tags;
                                p.soulMark.monster_id=uid;
                            }
                            for (int i=0;i<5;++i) if (p.skills[i].id==move) slot=i;
                            if (p.skills[slot].id!=move) p.skills[slot]=Skills(move);
                            require(p.skills[slot].id==move,"skill ID");
                            if (!p.soulMark.has_program_ || p.soulMark.program_.empty())
                                absent_marks.insert({uid,eid});
                            const auto& skill=p.skills[slot];
                            const auto& effects=row.at("effects");
                            const auto label="manifest move " + std::to_string(move);
                            require(row.at("power")==skill.power, label + " power");
                            require(effects.size()==skill.rawEffectRecords.size(), label + " count");
                            for (size_t i=0; i<effects.size(); ++i) {
                                const auto& actual=skill.rawEffectRecords[i];
                                require(effects.at(i).at(0)==actual.effect_id &&
                                        effects.at(i).at(1)==actual.args, label + " effect arguments");
                            }
                            const auto bound=Registries::bindings(skill);
                            for (const auto& raw:skill.rawEffectRecords)
                                if (!bound.contains(raw.effect_id)) absent_effects.insert({move,raw.effect_id});
                        },[=](ElfPet& p) {
                            if (move==38523) instant_kill_trait(p);
                        });
                        if (b.pet().id!=uid || b.pet().skills[slot].id!=move ||
                            b.c.currentState==State::CHOOSE_AFTER_DEATH) {
                            ++unavailable;
                            continue;
                        }
                        const auto allows=[](const Json& options,int slot) {
                            return std::ranges::any_of(options,[=](const Json& opt) {
                                return opt.at("type")=="skill" && opt.at("slot")==slot;
                            });
                        };
                        if (uid==4911 && slot!=4) {
                            // Both sides' first selection converts to the fifth.
                            b.large_target();
                            require(allows(menu(b.c,0),slot),"duel opening");
                            b.turn(slot);
                            ++setups;
                        } else if (uid==4816 && slot!=4) {
                            // Only a fifth can shut off the resonator.
                            b.large_target();
                            require(allows(menu(b.c,0),4),"Eve fifth");
                            b.turn(4);
                            ++setups;
                        } else if (uid==4500 && move==28328) {
                            // Damage, status and stat loss remove three scales.
                            for (int foe_move : {10008,20085,20016}) {
                                equip(b,foe_move,0,1);
                                b.turn(pass,0);
                                ++setups;
                            }
                        } else if (uid==4871 && move==38272) {
                            // Two 10% attempts. A roll need not succeed.
                            equip(b,10007,0,1);
                            b.turn(pass,0);
                            b.turn(pass,0);
                            setups += 2;
                        }
                        const auto choices=menu(b.c,0);
                        const auto foe=menu(b.c,1);
                        if (!allows(choices,slot)) {
                            ++locked;
                            break;
                        }
                        b.turn(slot,seed==17 && allows(foe,0)?0:pass);
                        if (std::ranges::any_of(b.events,[=](const BattleEvent& e) {
                            return e.type==EventType::EVENT_SKILL_USED && e.actor==0 && e.skill_id==move;
                        })) {
                            cast.insert(key);
                            used_moves.insert({uid,move});
                            if (icon) used_marks.insert({uid,icon});
                            if (b.c.ws.skill_exec_result[0]==SkillExecResult::HIT) {
                                hit.insert(key);
                                break;
                            }
                        }
                    } catch (const std::exception& e) {
                        errors.push_back({{"row",key},{"seed",seed},{"error",e.what()}});
                        break;
                    }
                }
            }
        }
    }
    require(requested.size()==6078 && moves.size()==4758 && icons.size()==302, "incomplete cross-product");
    std::vector<Key> skipped, missed;
    std::ranges::set_difference(requested,cast,std::back_inserter(skipped));
    std::ranges::set_difference(cast,hit,std::back_inserter(missed));
    Json report={{"absent_marks",absent_marks},{"absent_effects",absent_effects},{"pairs",moves.size()},{"moves_used",used_moves.size()},{"marks",icons.size()},
        {"marks_used",used_marks.size()},{"combinations",requested.size()},{"tries",runs},
        {"casts",cast.size()},{"hits",hit.size()},{"not_cast",skipped},{"not_hit",missed},
        {"unavailable",unavailable},{"setup_turns",setups},{"locked",locked},{"errors",errors}};
    std::cout << report.dump() << '\n';
    const std::vector<Key> zero_pp = {{3711,987,38319}, {4657,1859,28764}, {4657,1859,37429}};
    // 38319 has no usable PP with old icon 987. Its current version must
    // actually fire. The other two are explicit carried-only attacks.
    const std::vector<Key> zero_accuracy = {{4364,1588,35847}, {4364,2080,35847}};
    return absent_marks.empty() && absent_effects.empty() && errors.empty() && unavailable==0 && skipped==zero_pp && missed==zero_accuracy &&
        used_moves.size()==4756 &&
        used_marks.size()==302 ? 0 : 1;
}
}  // namespace learnset
