// Modified by twangrbag for DeepSee R Training (2026).
// 狩猎女神·阿尔忒弥斯 4745 —— 击败类效果获取 + 狩杀之的（完整版）
//
// 官方魂印（4399 图鉴问答页 pet_id 4745；机制解析 = 语料 idx=246）：
//   ① 自身拥有己方其他精灵专属特性中的击败类效果，自身登场时每拥有一种其他精灵的
//      击败类效果获得1层狩杀之魂，若对方不存在狩杀之的则将存活的对手标记为狩杀之的
//   ② 自身拥有狩杀之魂时，每回合开始若对手的体力不低于狩杀之的的体力则当回合自身使用
//      攻击技能时消耗1层狩杀之魂并为对手与狩杀之的附加等同于威力值的真实伤害，对场下
//      精灵造成致死伤害时其保留1点体力，若对手的体力不高于狩杀之的的体力则当回合自身
//      使用攻击技能时消耗1层狩杀之魂并令自身当回合造成的固定伤害、百分比伤害提升40%，
//      同时满足时，上述效果的触发无需消耗狩杀之魂
//   ③ 狩杀之的：在场的精灵被标记为狩杀之的时体力上限减少60%直到当回合结束，然后获得
//      等同于体力值的护盾、护罩，此护盾、护罩同时存在时狩杀之的无法对阿尔忒弥斯附加
//      异常状态;新的精灵被标记为狩杀之的时，解除原本的标记（boss无效）
//


//
// 完整版补充口径：
//   - 狩杀之的标记 = 她入场时把**存活的对手在场宠**标记（storage 记 side/slot）；
//     标记物死亡视为"不存在"（下次登场重标）；新标记解除旧标记。
//   - 上限 -60% 走 reduce_max_hp_pct 原语（削减量记账），**旧版回合结束后 1** 归还
//     （ROUND_END 会被死亡跳过，该时点恒经）；护盾/护罩 = 标记时当前体力值（source 锚定）。
//   - "两者同时存在时无法附加异常"：RuleCenter 条件回调（读标记宠两管余额）——
//     ⚠️ 回调拿不到施加者，第三方场下源施加也会被挡，v1 近似（源空间门待语料）。
//   - ②的两分支在回合开始判定并写回合旗；真伤分支在攻击 watcher 里结算：
//     威力值 = 变威力视图优先、面板兜底；标记宠在场 → 对手+标记各结算一次（双份）；
//     场下 → deal_off_field_true_damage（residue_floor=1 = 致死保留 1 点）。
//     粉伤 +40% = 粉管 AMP 条目（来源方桶）读回合旗。同时满足 → 两分支都开且不消耗。
#include "common.h"
#include "../moves_lib/add09_carrier.h"

namespace {

// ⚠️ 注册键 = effect_icon.effect_id（装配层 SoulMark.id 按 effect_id 查程序表）。
//    4745 是 monster id，只用于命名与注释——错键会让程序在真实对局挂不上
//    （2026-09-27 修复；effect_id 取自 unity 库 effect_icon 1948 行 [4745]→2354）。
constexpr int kArtemisMarkId = 2354;

// 狩杀之魂 storage 槽（与魂印 mark_id*100+n 系键错开，同 curse 命名风格）。
constexpr int kHuntSoulKey = 990474501;
// 狩杀之的标记（她的 storage：side / slot）。
constexpr int kMarkSideKey = 990474511;
constexpr int kMarkSlotKey = 990474512;
// 上限削减归还账（她的 storage：vector<{side,slot,amount}>）。
constexpr int kRestoreListKey = 990474513;
// ②回合旗（她的 storage：0/1 + 回合戳）。
constexpr int kRoundTrueKey = 990474514;
constexpr int kRoundPinkKey = 990474515;
constexpr int kPinkUsed = 1850006;  // 回合初满足条件且实际使用攻击后开启
constexpr int kRoundNoConsumeKey = 990474516;
constexpr int kRoundStampKey = 990474517;
// 标记宠的护盾/护罩 source 锚（ShieldBank/HoodBank source_id）。
constexpr int kMarkShieldSource = 474501;
constexpr int kMarkHoodSource = 474502;

struct MaxHpRestore {
    int side = -1;
    int slot = -1;
    int amount = 0;
};

// 登记的是本体的击败条款。击败后、未击败、被击败、另一个标记的收益均不进来。
// 击败节点可直接以狩神为主体执行。其余条款只借击败分支，不复制供体登场或常驻被动。
enum class Grant { node, whirl, genius, devil, giant, pegasus, aurora, entry };
struct Loan {int mark; Grant grant;};
constexpr Loan loans[]={
    {982,Grant::node},{1083,Grant::node},{2142,Grant::node},{2193,Grant::node},
    {2378,Grant::node},{2537,Grant::entry},{2129,Grant::whirl},{2314,Grant::genius},
    {1241,Grant::devil},{2353,Grant::giant},{2365,Grant::pegasus},{2031,Grant::aurora}
};
constexpr int kWhirl=1850200, kDevil=1850201, kGiantSpent=1850202, kGiantEnd=1850203;
constexpr int kRelay=1850204, kSeal=1850205, kWired=1850206, kTransfer=1850300;

// 同号只取一个仍在背包中的供体。阵亡不等于消逝，同类另一只仍可继续供给。
const SoulMark* supplier(BattleContext* c,int s,int id){
    for(int i=0;i<6;++i){
        const auto& m=c->seerRobot[s].elfPets[i].soulMark;
        if(i!=c->on_stage[s] && m.id==id && m.has_program_ && !c->is_vanished(s,i))return &m;
    }
    return nullptr;
}
int readKey(const ElfPet& p,int key){
    auto it=p.soulmark_storage.find(key);
    return it==p.soulmark_storage.end()?0:any_int_or(it->second);
}
bool giantActive(BattleContext* c,int s){
    auto& mem=c->getPet(s).on_stage_storage;
    auto it=mem.find(kGiantEnd);
    return it!=mem.end() && any_int_or(it->second)>=c->roundCount;
}
void huntDefeat(BattleContext* c,int s,const BattleEvent& e){
    int t=1-s;
    auto& p=c->getPet(s);
    if(e.actor!=s || e.target!=t || e.slot!=c->on_stage[t] ||
       e.cause==int(DefeatCause::HP_CONSUME) || p.hp<=0)return;
    auto& mem=p.on_stage_storage;
    for(auto loan:loans){
        const auto* donor=supplier(c,s,loan.mark);
        if(!donor)continue;
        const auto& row=donor->args.owned_int_args;
        switch(loan.grant){
        case Grant::whirl:
            if(c->has_any_active_abnormal_status(t))
                p.soulmark_storage[kWhirl]=readKey(p,kWhirl)+row.at(4);
            break;
        case Grant::genius:
            if(g_core->has_active_anomaly(c,t,int(AbnormalStatusId::Paralysis))){
                for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i)
                    if(int end=c->abnormal_status_end_round[t][i];end>c->roundCount)
                        mem[kTransfer+i]=end-c->roundCount;
            }
            break;
        case Grant::devil:
            p.soulmark_storage[kDevil]=readKey(p,kDevil)+1;
            break;
        case Grant::giant:
            if(!readKey(p,kGiantSpent)){
                // 法天象地·君，三回合含触发当轮。下场只结束本次窗口。
                p.soulmark_storage[kGiantSpent]=1;
                g_core->reset_hp(c,s,100);
                for(int i=0;i<5;++i)g_core->pp_restore_slot(c,s,c->on_stage[s],i);
                g_core->dispel_active_anomalies(c,s);
                mem[kGiantEnd]=c->roundCount+2;
                c->rule_center_.grant_immune(s,int(ImmunityType::ANOMALY),coverage_all(),0,3,
                    c->roundCount,loan.mark,true,EffectScope::ON_STAGE,c->on_stage[s],0,loan.mark);
            }
            break;
        case Grant::pegasus:mem[kRelay]=1;break;
        case Grant::aurora:
            if(c->skill_use_seq[s]>c->ws.skill_use_seq_round_start[s] &&
               c->ws.skill_type_view[s]!=int(SkillType::Attribute)) mem[kSeal]=row.at(3);
            break;
        default:break; // 已有节点和重触发须等击败时点，不能在死亡通知里提前运行。
        }
    }
}
void onReplacement(BattleContext* c,int s,const BattleEvent& e){
    int t=1-s;
    if(e.actor!=t)return;
    auto& mem=c->getPet(s).on_stage_storage;
    for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i){
        auto it=mem.find(kTransfer+i);
        if(it==mem.end())continue;
        const int first=c->roundCount+int(e.switch_cause==int(SwitchCause::DEATH));
        g_core->set_abnormal_status_end_round(c,t,i,first+any_int_or(it->second));
        mem.erase(it);
    }
    if(auto it=mem.find(kSeal);it!=mem.end()){
        const int count=any_int_or(it->second);
        mem.erase(it);
        c->rule_center_.grant_seal(t,c->on_stage[t],2031,t,SealKind::SEAL_ATTRIBUTE,
            count,0,false,EffectScope::ON_STAGE);
    }
    if(auto it=mem.find(kRelay);it!=mem.end()){
        const bool first=any_int_or(it->second)==1;
        mem.erase(it);
        auto r=g_core->apply_anomaly(c,t,int(AbnormalStatusId::Fear),random_anomaly_duration(),s);
        if(first && !anomaly_triggered(r)){
            for(int i=0;i<6;++i){
                g_core->stat_drop(c,t,i,1,s);
                g_core->stat_change(c,s,i,1);
            }
            mem[kRelay]=2;
        }
    }
}
void watchLoans(BattleContext* c,int s){
    // 首发的背包装配和实际登场都可到达 early 节点。每次在场只装一份，
    // 不让一次击败累加两层，也不让一次补位耗掉连续两次的接力。
    auto& mem=c->getPet(s).on_stage_storage;
    if(auto it=mem.find(kWired);it!=mem.end() &&
       any_int_or(it->second)==c->watcher_valid_id[s])return;
    mem[kWired]=c->watcher_valid_id[s];
    auto watch=[&](EventType type,auto fn){
        c->event_center_.register_watcher(type,s,c->roundCount,0,false,
            [s,fn](BattleContext* b,const BattleEvent& e){fn(b,s,e);},
            WatcherScope::ON_STAGE,c->watcher_valid_id[s],kArtemisMarkId,BattleCallbackCopy::Audited);
    };
    watch(EventType::EVENT_OPPONENT_DEFEATED,huntDefeat);
    watch(EventType::EVENT_ENTER_STAGE,onReplacement);
    watch(EventType::EVENT_ATTACK_RESOLVED,[](BattleContext* b,int side,const BattleEvent& ev){
        if(ev.actor!=side || b->getPet(side).hp<=0 || b->getPet(1-side).hp<=0)return;
        const int n=readKey(b->getPet(side),kDevil);
        // 只借击败带来的概率增量，不能把咤克斯自带的 15% 一并借走。
        if(n)if(auto m=supplier(b,side,1241))
            if(roll_soul_percent(*b,1241,0,side,1-side,n*m->args.owned_int_args.at(7)))
                g_core->force_hp_to_zero(b,1-side,side);
    });
}
EffectResult borrowedPhase(BattleContext* c,const SoulNodeArgs& a){
    const int s=a.owner,t=1-s;
    if(c->on_stage[s]!=a.host_slot || c->getPet(s).hp<=0)return EffectResult::kOk;
    auto& p=c->getPet(s);
    if(c->currentState==State::BATTLE_FIRST_MOVE_RIGHT){
        if(c->roundChoice[s][0]==1)
            c->ws.preemptive_level[s]+=readKey(p,kWhirl)+int(giantActive(c,s));
    }else if(c->currentState==State::BATTLE_ROUND_START){
        if(int n=readKey(p,kDevil))if(auto m=supplier(c,s,1241)){
            const auto& row=m->args.owned_int_args;
            c->ws.damage_add_pct[s]+=n*row.at(5);
            c->ws.damage_reduce_add[s][0]+=n*row.at(6);
        }
    }else if(c->currentState==State::BATTLE_OPPONENT_DEFEAT_STATUS){
        if(find_defeated_foe_slot(c,s)<0)return EffectResult::kOk;
        for(auto loan:loans){
            if(loan.grant!=Grant::node && loan.grant!=Grant::entry)continue;
            auto donor=supplier(c,s,loan.mark);
            if(!donor)continue;
            if(loan.grant==Grant::entry){
                // 2537 和 2142 的「自身」都指借用者，不能给狩神安装工程型的禁药。
                g_core->retrigger_entrance(c,s,a.host_slot);
                continue;
            }
            for(const auto& node:donor->program_){
                if(node.trigger_state!=State::BATTLE_OPPONENT_DEFEAT_STATUS || !node.effect_fn)continue;
                std::vector<int> v{s,t,a.host_slot};
                const auto& row=donor->args.owned_int_args;
                for(size_t i=2;i<row.size();++i)v.push_back(row[i]);
                node.effect_fn(c,EffectArgs(std::move(v)));
            }
        }
    }else if(giantActive(c,s) && c->getPet(t).hp>0 &&
             c->skill_use_seq[s]>c->ws.skill_use_seq_round_start[s] &&
             c->ws.skill_type_view[s]!=int(SkillType::Attribute)){
        g_core->drain_hp_amount(c,s,t,300);
    }
    return EffectResult::kOk;
}

int hunt_soul_of(BattleContext* ctx, int side, int slot) {
    auto& storage = ctx->seerRobot[side].elfPets[slot].soulmark_storage;
    auto it = storage.find(kHuntSoulKey);
    return it == storage.end() ? 0 : any_int_or(it->second);
}

void set_hunt_soul(BattleContext* ctx, int side, int slot, int n) {
    ctx->seerRobot[side].elfPets[slot].soulmark_storage[kHuntSoulKey] = n;
}

// 当前狩杀之的（存活且未消逝才算"存在"）；无 → slot=-1。
int marked_slot_of(BattleContext* ctx, int owner, int* mark_side_out = nullptr) {
    auto& storage = ctx->seerRobot[owner].elfPets[ctx->on_stage[owner]].soulmark_storage;
    auto sit = storage.find(kMarkSideKey);
    auto lit = storage.find(kMarkSlotKey);
    if (sit == storage.end() || lit == storage.end()) {
        return -1;
    }
    const int mark_side = any_int_or(sit->second);
    const int mark_slot = any_int_or(lit->second);
    if (mark_side < 0 || mark_side > 1 || mark_slot < 0 || mark_slot > 5) {
        return -1;
    }
    ElfPet& pet = ctx->seerRobot[mark_side].elfPets[mark_slot];
    if (pet.hp <= 0 || ctx->is_vanished(mark_side, mark_slot)) {
        return -1;   // 标记物死亡/消逝 → 视为不存在
    }
    if (mark_side_out) {
        *mark_side_out = mark_side;
    }
    return mark_slot;
}

// ── ③ 标记动作：上限-60%（记账待归还）+ 护盾/护罩 = 当前体力值 ──
void apply_hunt_mark(BattleContext* ctx, int owner, int mark_side, int mark_slot) {
    auto& her = ctx->seerRobot[owner].elfPets[ctx->on_stage[owner]].soulmark_storage;
    her[kMarkSideKey] = mark_side;
    her[kMarkSlotKey] = mark_slot;

    if (g_core && g_core->reduce_max_hp_pct) {
        // 削减向上取整、同步压低当前体力；原语返回**新上限**，削减量 = 前-后（归还用）。
        ElfPet& target_before = ctx->seerRobot[mark_side].elfPets[mark_slot];
        const int before = target_before.numericalBase[NumericalPropertyIndex::HP];
        const int after = g_core->reduce_max_hp_pct(ctx, mark_side, mark_slot,
                                                    /*pct=*/60, /*floor=*/1);
        if (after > 0 && before - after > 0) {
            std::vector<MaxHpRestore> list;
            auto it = her.find(kRestoreListKey);
            if (it != her.end()) {
                list = std::any_cast<std::vector<MaxHpRestore>>(it->second);
            }
            list.push_back(MaxHpRestore{mark_side, mark_slot, before - after});
            her[kRestoreListKey] = list;
        }
    }
    ElfPet& marked = ctx->seerRobot[mark_side].elfPets[mark_slot];
    const int hp_value = marked.hp;
    marked.shield_bank_.add(ShieldBank::kSoulShieldPriority, hp_value, kMarkShieldSource,
                            /*duration=*/0);
    marked.hood_bank_.add(ShieldBank::kSoulShieldPriority, hp_value, kMarkHoodSource,
                          /*duration=*/0);
}

// 286：只有标记宠在场、双盾仍在时才限制它。镜像双方独立查询。
bool protected_from_prey(const BattleContext* c, int owner) {
    const int foe=1-owner;
    const auto& self=c->seerRobot[owner].elfPets[c->on_stage[owner]];
    const auto& mem=self.soulmark_storage;
    const auto mark=mem.find(kMarkSlotKey);
    if (self.soulMark.id!=kArtemisMarkId || mark==mem.end()
        || any_int_or(mark->second,-1)!=c->on_stage[foe]) return false;
    const auto& pet=c->seerRobot[foe].elfPets[c->on_stage[foe]];
    return pet.shield_bank_.quantity_of(kMarkShieldSource)>0
        && pet.hood_bank_.quantity_of(kMarkHoodSource)>0;
}

// ── ①② 登场节点（early+STAGE）：获取副本 + 狩杀之魂 + 狩杀之的标记 + 免疫票 ──
EffectResult soulmark_4745_entrance_acquire(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx) {
        return EffectResult::kOk;
    }
    const int owner = resolve_owner_from_args(ctx, args);
    const int self_slot = resolve_subject_slot_from_args(args);
    if (owner < 0 || owner > 1 || self_slot < 0 || ctx->on_stage[owner] != self_slot) {
        return EffectResult::kOk;   // 非登场激活（战斗开始背包扫）不 acquisition
    }

    // 重触发只重算魂层，不重复安装在场监听。
    int count=0;
    for(auto loan:loans)if(supplier(ctx,owner,loan.mark))++count;
    set_hunt_soul(ctx,owner,self_slot,count);
    if(count && ctx->currentState!=State::BATTLE_OPPONENT_DEFEAT_STATUS)
        watchLoans(ctx,owner);

    // ① 狩杀之的：对方不存在（无标记/标记物已死）→ 标记存活的对手在场宠。
    if (marked_slot_of(ctx, owner) < 0) {
        const int foe = 1 - owner;
        const int foe_slot = ctx->on_stage[foe];
        ElfPet& target = ctx->seerRobot[foe].elfPets[foe_slot];
        if (target.hp > 0 && !ctx->is_vanished(foe, foe_slot)) {
            apply_hunt_mark(ctx, owner, foe, foe_slot);
        }
    }

    // ③ 免疫票：标记宠两管同时在 → 她免异常（条件回调实时判，入场授一次、覆盖键刷新）。
    ctx->rule_center_.grant_immune(
        owner, static_cast<int>(ImmunityType::ANOMALY), coverage_all(), /*anomaly_mask=*/0,
        /*duration_rounds=*/0, ctx->roundCount, /*source_id=*/0, /*soul=*/false,
        EffectScope::ON_STAGE, /*source_slot=*/-1, /*counts=*/0,
        /*source_effect_id=*/kArtemisMarkId, static_cast<int>(ImmunityTier::Modern),
        [owner](const BattleContext* b,int){ return protected_from_prey(b,owner); });

    // ② 粉伤 +40% 条目（来源方桶，一场一次；是否生效读回合旗）。
    const int pink_key = 990474518 + owner;
    if (!ctx->plugin_storage.count(pink_key)) {
        ctx->plugin_storage[pink_key] = true;
        ctx->register_default_pink_effect(
            PinkDamagePhase::AMP, owner,
            [](BattleContext* c, int bucket_owner) {
                if (!c || bucket_owner < 0 || bucket_owner > 1) {
                    return;
                }
                // 增粉从来源方桶读：只增幅她打出去的粉。
                PinkDamageResolved& r = c->resolvedPink;
                if (r.actor != bucket_owner || r.final <= 0) {
                    return;
                }
                auto& storage = c->seerRobot[bucket_owner]
                                     .elfPets[c->on_stage[bucket_owner]].soulmark_storage;
                auto stamp = storage.find(kRoundStampKey);
                auto flag = storage.find(kPinkUsed);
                if (stamp == storage.end() || flag == storage.end()) {
                    return;
                }
                if (any_int_or(stamp->second) != c->roundCount
                    || any_int_or(flag->second) <= 0) {
                    return;
                }
                const int pct=c->getPet(bucket_owner).soulMark.args.owned_int_args.at(0);
                r.final = r.final * (100 + pct) / 100;
            });
    }

    // ② 真伤触发 watcher（一场一次；回合旗+狩杀之魂在回调里守卫）。
    const int true_key = 990474528 + owner;
    if (!ctx->plugin_storage.count(true_key)) {
        ctx->plugin_storage[true_key] = true;
        ctx->event_center_.register_watcher(
            EventType::EVENT_SKILL_USED, owner, ctx->roundCount,
            /*duration_rounds=*/0, /*once=*/false,
            [owner](BattleContext* c, const BattleEvent& ev) {
                if (!c || ev.actor != owner || !g_core) {
                    return;
                }
                const int host = c->find_mark_in_roster(ev.actor, kArtemisMarkId);
                if (host < 0 || c->on_stage[ev.actor] != host) {
                    return;   // 她不在场不结算
                }
                if (ev.used_attribute) {
                    return;   // 只认攻击技能
                }
                auto& storage = c->seerRobot[ev.actor].elfPets[host].soulmark_storage;
                auto stamp = storage.find(kRoundStampKey);
                if (stamp == storage.end()
                    || any_int_or(stamp->second) != c->roundCount) {
                    return;   // 本回合未判定（无狩杀之魂/无标记）
                }
                const bool strike=any_int_or(storage[kRoundTrueKey])>0;
                const bool amplify=any_int_or(storage[kRoundPinkKey])>0;
                const int left=hunt_soul_of(c,ev.actor,host);
                if (left<=0 || (!strike && !amplify)) return;
                if (!any_int_or(storage[kRoundNoConsumeKey])) set_hunt_soul(c,ev.actor,host,left-1);
                if (amplify) storage[kPinkUsed]=1;
                if (!strike) return;
                // 威力值：变威力视图优先，面板兜底（视图 value=-1 = 未物化）。
                const int idx = c->roundChoice[ev.actor][1];
                int power = 0;
                if (idx >= 0 && idx < static_cast<int>(c->getPet(ev.actor).skills.size())) {
                    power = c->getPet(ev.actor).skills[static_cast<std::size_t>(idx)].power;
                }
                const auto& view = c->ws.skill_power_view[ev.actor];
                if (view.rewritten && view.value >= 0) {
                    power = view.value;
                }
                if (power <= 0) {
                    return;
                }
                const int foe = 1 - ev.actor;
                // 一次对在场附加；一次对被标记的印记附加（标记宠在场=同只 → 双份，idx=246）。
                if (g_core->deal_true_damage) {
                    g_core->deal_true_damage(c, foe, power, ev.actor);
                }
                int mark_side = -1;
                const int mark_slot = marked_slot_of(c, ev.actor, &mark_side);
                if (mark_side < 0 || mark_slot < 0) {
                    return;
                }
                if (mark_side == foe && mark_slot == c->on_stage[foe]) {
                    if (g_core->deal_true_damage) {
                        g_core->deal_true_damage(c, foe, power, ev.actor);
                    }
                    return;
                }
                // 场下标记宠：致死保留 1 点体力（residue_floor=1）。
                if (g_core->deal_off_field_true_damage) {
                    g_core->deal_off_field_true_damage(c, mark_side, mark_slot, power,
                                                       ev.actor, /*residue_floor=*/1);
                }
            },
            WatcherScope::TEAM,0,kArtemisMarkId,BattleCallbackCopy::Audited);
    }

    // 每个副本执行前仅检查本条供体是否消逝，不整队抹除。已得魂层留到下场。
    return EffectResult::kOk;
}

// ── ② 回合开始判定：对手体力 vs 狩杀之的体力 → 两分支回合旗（同时满足不消耗）──
EffectResult soulmark_4745_round_judge(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx) {
        return EffectResult::kOk;
    }
    const int owner = resolve_owner_from_args(ctx, args);
    const int self_slot = resolve_subject_slot_from_args(args);
    if (owner < 0 || owner > 1 || self_slot < 0 || ctx->on_stage[owner] != self_slot) {
        return EffectResult::kOk;
    }
    auto& storage = ctx->seerRobot[owner].elfPets[self_slot].soulmark_storage;
    // 先清回合旗（上一轮的作废）。
    storage[kRoundTrueKey] = 0;
    storage[kRoundPinkKey] = 0;
    storage[kPinkUsed] = 0;
    storage[kRoundNoConsumeKey] = 0;
    storage[kRoundStampKey] = ctx->roundCount;

    if (hunt_soul_of(ctx, owner, self_slot) <= 0) {
        return EffectResult::kOk;   // 没有狩杀之魂：②整条不触发
    }
    int mark_side = -1;
    const int mark_slot = marked_slot_of(ctx, owner, &mark_side);
    if (mark_slot < 0) {
        return EffectResult::kOk;   // 没有存活的狩杀之的可比
    }
    const int foe = 1 - owner;
    const int opp_hp = ctx->seerRobot[foe].elfPets[ctx->on_stage[foe]].hp;
    const int mark_hp = ctx->seerRobot[mark_side].elfPets[mark_slot].hp;
    // 不低于 → 真伤分支；不高于 → 粉增伤分支；相等（含标记宠就是在场对手）→ 双开不消耗。
    if (opp_hp >= mark_hp) {
        storage[kRoundTrueKey] = 1;
    }
    if (opp_hp <= mark_hp) {
        storage[kRoundPinkKey] = 1;
    }
    storage[kRoundNoConsumeKey] = (opp_hp == mark_hp) ? 1 : 0;
    return EffectResult::kOk;
}

// ── ③ 上限归还（旧版回合结束后 1：死亡跳过 ROUND_END 时该时点仍恒经）──
EffectResult soulmark_4745_restore_max_hp(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx) {
        return EffectResult::kOk;
    }
    const int owner = resolve_owner_from_args(ctx, args);
    if (owner < 0 || owner > 1) {
        return EffectResult::kOk;
    }
    for (int slot = 0; slot < 6; ++slot) {
        if (ctx->seerRobot[owner].elfPets[slot].soulMark.id != kArtemisMarkId) {
            continue;
        }
        auto& storage = ctx->seerRobot[owner].elfPets[slot].soulmark_storage;
        auto it = storage.find(kRestoreListKey);
        if (it == storage.end()) {
            continue;
        }
        auto list = std::any_cast<std::vector<MaxHpRestore>>(it->second);
        storage.erase(it);
        if (g_core && g_core->raise_max_hp_flat) {
            for (const MaxHpRestore& r : list) {
                const int rc = g_core->raise_max_hp_flat(ctx, r.side, r.slot, r.amount);
            }
        }
    }
    return EffectResult::kOk;
}

// 离场钩子：狩杀之魂下场不保留（官方实测）。手动扫槽定位（find_pet_with_soulmark
// 的 hp>0 门会把阵亡的她剔掉，而阵亡下场同样要清）。
void artemis_exit_clear_hunt_soul(BattleContext* ctx, int owner) {
    if (!ctx || owner < 0 || owner > 1) {
        return;
    }
    for (int slot = 0; slot < 6; ++slot) {
        ElfPet& pet = ctx->seerRobot[owner].elfPets[slot];
        if (pet.soulMark.id == kArtemisMarkId) {
            set_hunt_soul(ctx, owner, slot, 0);
            pet.soulmark_storage.erase(kRoundStampKey);
        }
    }
}

}  // namespace

// 程序链路：登场（获取+标记+免疫）、回合开始（②判定）、旧回合末1（③上限归还）。
SOUL_PROGRAM(kArtemisMarkId,
             {SoulMarkNodeRef(State::OPERATION_ENTER_EXIT_STAGE, &soulmark_4745_entrance_acquire,
                              /*once=*/false, /*early=*/true, SoulScope::STAGE),
              SoulMarkNodeRef(State::BATTLE_ROUND_START, &soulmark_4745_round_judge,
                              /*once=*/false, /*early=*/false, SoulScope::STAGE),
              SoulMarkNodeRef(State::BATTLE_OLD_ROUND_END_1, &soulmark_4745_restore_max_hp,
                              /*once=*/false, /*early=*/false, SoulScope::ROSTER),
              SOUL_NODE(State::BATTLE_FIRST_MOVE_RIGHT,&borrowedPhase,false,false,SoulScope::STAGE,true),
              SOUL_NODE(State::BATTLE_ROUND_START,&borrowedPhase,false,false,SoulScope::STAGE,true),
              SOUL_NODE(State::BATTLE_FIRST_AFTER_ACTION,&borrowedPhase,false,false,SoulScope::STAGE,true),
              SOUL_NODE(State::BATTLE_SECOND_AFTER_ACTION,&borrowedPhase,false,false,SoulScope::STAGE,true),
              SOUL_NODE(State::BATTLE_OPPONENT_DEFEAT_STATUS,&borrowedPhase,false,false,SoulScope::STAGE,true)});
SOUL_MARK_HOOKS(kArtemisMarkId, nullptr, &artemis_exit_clear_hunt_soul);
