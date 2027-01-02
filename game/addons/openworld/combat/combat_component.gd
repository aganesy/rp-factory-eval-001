class_name CombatComponent
extends RefCounted
## Health, attacks, a skill and a dodge for one entity. Players and enemies use the same one.
##
## The entity owns it: it calls [method step] in its own step, includes [method export_state] in its
## state and moves its body as [method moves_freely] and [method dodge_velocity] say.
##
## Events of the entity: [code]attack_started[/code], [code]damaged[/code], [code]dodged[/code],
## [code]healed[/code] and [code]defeated[/code]. An attacker also reports [code]hit[/code].
## Elements add [code]element_applied[/code], [code]reacted[/code] and [code]released[/code].

enum Act { NONE, ATTACK, SKILL, DODGE }

## Steps add up rounding errors. Times this close are equal.
const EPSILON: float = 0.00001

var stats: CombatStats:
	set(value):
		stats = value
		# The arena sorts its fighters by team.
		if arena and arena.find(id()) == self:
			arena.add(self)
## Normal attacks in the order of the combo.
var combo: Array[AttackData] = []
var skill: AttackData
var dodge: DodgeData
## Node that gives the position and the direction. The direction is -z.
var body: Node3D
var arena: CombatArena
## Called with the cost of a dodge. Returns whether the fighter could pay. Without it a dodge is free.
var spend_stamina: Callable
## Switched off while the fighter cannot start anything, for example on a wall.
var can_start: bool = true

var health: float
var act: Act = Act.NONE
## Seconds since the current act started.
var elapsed: float = 0.0
## Position of the current or next attack in the combo.
var combo_index: int = 0
var skill_cooldown: float = 0.0
var elements: ElementStatus = ElementStatus.new()

var _entity: SimEntity
var _hit: Array[StringName] = []
## Fighters that have already reacted to the current attack.
var _reacted: Array[StringName] = []
var _held: int = 0
var _queued: bool = false
var _dodge_direction: Vector2 = Vector2.ZERO


func _init(entity: SimEntity, p_body: Node3D, p_stats: CombatStats) -> void:
	_entity = entity
	body = p_body
	stats = p_stats
	health = stats.max_health


func id() -> StringName:
	return _entity.id


func is_present() -> bool:
	return is_instance_valid(_entity) and is_instance_valid(body)


func is_defeated() -> bool:
	return health <= 0.0


## Whether the other one is in the same team.
func is_ally(other: CombatComponent) -> bool:
	return not stats.team.is_empty() and other.stats.team == stats.team


func is_invulnerable() -> bool:
	return act == Act.DODGE and elapsed < dodge.invulnerable - EPSILON


## Whether the entity may walk and jump. Attacks, dodges and some reactions hold it.
func moves_freely() -> bool:
	return act == Act.NONE and not is_defeated() and not elements.is_held()


## Speed on x and z during a dodge, and zero at any other time.
func dodge_velocity() -> Vector2:
	return _dodge_direction * dodge.speed if act == Act.DODGE else Vector2.ZERO


## The attack that runs now, or null.
func current_attack() -> AttackData:
	match act:
		Act.ATTACK:
			return combo[combo_index]
		Act.SKILL:
			return skill
	return null


## Whether the current attack only warns and cannot hit yet.
func is_warning() -> bool:
	var attack: AttackData = current_attack()
	return attack != null and elapsed < attack.startup - EPSILON


## Whether the current attack hits now.
func is_striking() -> bool:
	var attack: AttackData = current_attack()
	return attack != null and not is_warning() and elapsed < attack.startup + attack.active - EPSILON


## Advance one tick. [param direction] is the wanted direction on x and z in the world.
func step(command: EntityCommand, direction: Vector2, delta: float) -> void:
	var pressed: int = command.actions & ~_held
	_held = command.actions
	skill_cooldown = maxf(skill_cooldown - delta, 0.0)
	if is_defeated():
		return
	var was_held: bool = elements.is_held()
	for pulse: Dictionary in elements.step(delta):
		lose_health(pulse["amount"], pulse["source"], pulse["cause"])
	if is_defeated() or elements.is_held():
		return
	if was_held:
		_entity.happened.emit(&"released", {})
	if act != Act.NONE:
		_continue(pressed, direction, delta)
	if act == Act.NONE and can_start:
		_start(pressed, direction)


## Stop the current act, for example when the character starts to climb. Cooldowns go on.
func interrupt() -> void:
	act = Act.NONE
	elapsed = 0.0
	combo_index = 0
	_queued = false
	_hit.clear()
	_reacted.clear()


## Take a hit. Returns the damage, which is 0 if the fighter avoided it.
## [param reacted] has the fighters that have already reacted to the same attack. They take no more elements
## from it, so reactions that spread always come to an end.
func receive(attacker: CombatComponent, attack: AttackData, reacted: Array[StringName] = []) -> float:
	if is_defeated() or is_invulnerable():
		return 0.0
	var caused: Array[ReactionData] = []
	if attack.element and attack.element_strength > 0.0 and id() not in reacted:
		caused = elements.apply(attack.element, attack.element_strength, arena.reactions)
		_entity.happened.emit(&"element_applied", {"element": String(attack.element.name), "source": String(attacker.id())})
	var amount: float = maxf(arena.formula.compute(attacker.stats, stats, attack), 0.0)
	for reaction: ReactionData in caused:
		amount *= reaction.multiplier
		_entity.happened.emit(&"reacted", {"reaction": String(reaction.name), "source": String(attacker.id())})
	lose_health(amount, attacker.id(), attack.name)
	if not caused.is_empty():
		reacted.append(id())
	for reaction: ReactionData in caused:
		_react(reaction, attacker, reacted)
	return amount


## Lower the health and report it. Effects such as burning call this too.
func lose_health(amount: float, source: StringName, cause: StringName) -> void:
	if is_defeated() or amount <= 0.0:
		return
	health = maxf(health - amount, 0.0)
	_entity.happened.emit(&"damaged", {"amount": amount, "health": health, "source": String(source), "cause": String(cause)})
	if is_defeated():
		interrupt()
		elements.clear()
		_entity.happened.emit(&"defeated", {"source": String(source)})


## Restore health. It also brings back a defeated fighter.
func heal(amount: float) -> void:
	var before: float = health
	health = clampf(health + amount, before, maxf(stats.max_health, before))
	if health > before:
		_entity.happened.emit(&"healed", {"amount": health - before, "health": health})


func export_state() -> Dictionary:
	var hit: Array[String] = []
	for target: StringName in _hit:
		hit.append(String(target))
	var reacted: Array[String] = []
	for target: StringName in _reacted:
		reacted.append(String(target))
	return {"health": health, "act": act, "elapsed": elapsed, "combo": combo_index, "skill_cooldown": skill_cooldown,
			"hit": hit, "reacted": reacted, "held": _held, "queued": _queued, "dodge": [_dodge_direction.x, _dodge_direction.y],
			"elements": elements.export_state()}


func restore_state(state: Dictionary) -> void:
	health = state["health"]
	act = int(state["act"]) as Act
	elapsed = state["elapsed"]
	combo_index = int(state["combo"])
	skill_cooldown = state["skill_cooldown"]
	_hit.clear()
	for target: String in state["hit"]:
		_hit.append(StringName(target))
	_reacted.clear()
	for target: String in state["reacted"]:
		_reacted.append(StringName(target))
	_held = int(state["held"])
	_queued = state["queued"]
	_dodge_direction = Vector2(state["dodge"][0], state["dodge"][1])
	elements.restore_state(state["elements"])


func _start(pressed: int, direction: Vector2) -> void:
	if pressed & EntityCommand.Action.DODGE and _start_dodge(direction):
		return
	if pressed & EntityCommand.Action.SKILL and skill != null and skill_cooldown <= EPSILON:
		_begin(Act.SKILL)
		skill_cooldown = skill.cooldown
		_report_attack()
	elif pressed & EntityCommand.Action.ATTACK and not combo.is_empty():
		_begin(Act.ATTACK)
		_report_attack()


func _start_dodge(direction: Vector2) -> bool:
	if dodge == null or spend_stamina.is_valid() and not spend_stamina.call(dodge.stamina_cost):
		return false
	_begin(Act.DODGE)
	# Without a direction the fighter steps back.
	var back: Vector3 = body.global_basis.z
	_dodge_direction = (direction if not direction.is_zero_approx() else Vector2(back.x, back.z)).normalized()
	_entity.happened.emit(&"dodged", {})
	return true


func _continue(pressed: int, direction: Vector2, delta: float) -> void:
	elapsed += delta
	if act == Act.DODGE:
		if elapsed >= dodge.duration - EPSILON:
			interrupt()
		return
	var attack: AttackData = current_attack()
	# One press during an attack is kept, so that a combo needs no exact timing.
	if act == Act.ATTACK and pressed & EntityCommand.Action.ATTACK:
		_queued = true
	if elapsed >= attack.startup - EPSILON and elapsed - delta < attack.startup + attack.active - EPSILON:
		_strike(attack)
	# A dodge ends the pause after an attack early, but not the attack itself.
	var recovers: bool = elapsed >= attack.startup + attack.active - EPSILON
	if recovers and pressed & EntityCommand.Action.DODGE and _start_dodge(direction):
		return
	if recovers and _queued and combo_index + 1 < combo.size():
		var next: int = combo_index + 1
		_begin(Act.ATTACK)
		combo_index = next
		_report_attack()
	elif elapsed >= attack.duration() - EPSILON:
		var again: bool = _queued
		interrupt()
		if again:
			_begin(Act.ATTACK)
			_report_attack()


func _react(reaction: ReactionData, attacker: CombatComponent, reacted: Array[StringName]) -> void:
	if not is_defeated():
		if reaction.hold_time > 0.0:
			elements.hold = maxf(elements.hold, reaction.hold_time)
			interrupt()
		if reaction.pulses > 0:
			elements.add_pulses(reaction, attacker.id(), arena.formula.compute(attacker.stats, stats, _effect(reaction, reaction.pulse_damage)))
	if reaction.area_radius <= 0.0:
		return
	var area: AttackData = _effect(reaction, reaction.area_damage)
	area.element = reaction.area_element
	area.element_strength = reaction.area_strength
	var centre: Vector3 = body.global_position + Vector3.UP * stats.hurt_height / 2.0
	for target: CombatComponent in arena.fighters():
		var is_friend: bool = target == attacker or not attacker.stats.team.is_empty() and target.stats.team == attacker.stats.team
		if not is_friend and CombatArena.touches(centre, centre, reaction.area_radius, target):
			target.receive(attacker, area, reacted)


## Lets reactions use the same formula as attacks.
static func _effect(reaction: ReactionData, damage: float) -> AttackData:
	var effect: AttackData = AttackData.new()
	effect.name = reaction.name
	effect.damage = damage
	return effect


func _begin(p_act: Act) -> void:
	interrupt()
	act = p_act


func _report_attack() -> void:
	var attack: AttackData = current_attack()
	_entity.happened.emit(&"attack_started", {"attack": String(attack.name), "startup": attack.startup})


func _strike(attack: AttackData) -> void:
	if arena == null:
		return
	var centre: Vector3 = body.global_transform * attack.hit_offset
	var end: Vector3 = body.global_transform * (attack.hit_offset + Vector3.FORWARD * attack.hit_length)
	for target: CombatComponent in arena.fighters():
		if target == self or target.id() in _hit:
			continue
		if not attack.hits_own_team and is_ally(target):
			continue
		if not CombatArena.touches(centre, end, attack.hit_radius, target):
			continue
		# A target that dodges through the attack has avoided it for good.
		_hit.append(target.id())
		var amount: float = target.receive(self, attack, _reacted)
		if amount > 0.0:
			_entity.happened.emit(&"hit", {"target": String(target.id()), "amount": amount, "attack": String(attack.name)})
		if is_defeated():
			return
