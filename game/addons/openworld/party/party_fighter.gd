class_name PartyFighter
extends Fighter
## Up to four characters that take turns in one body. Use it in place of [Fighter] for the player.
##
## A switch changes who fights and nothing else: position, facing, motion, the way to move and the stamina
## belong to the body, and so do elements on it. A switch on a wall or in the air goes on there. It ends an
## attack at once, and is refused during a dodge and while a reaction holds the body.
##
## Events: [code]switched[/code] with [code]from[/code] and [code]to[/code], and
## [code]party_defeated[/code] when nobody is left. The health and cooldown of the others is kept here.

const MAX_MEMBERS: int = 4
const SWITCHES: Array[EntityCommand.Action] = [EntityCommand.Action.SWITCH_1, EntityCommand.Action.SWITCH_2,
		EntityCommand.Action.SWITCH_3, EntityCommand.Action.SWITCH_4]

## They replace the values of [Fighter] itself.
@export var members: Array[PartyMember] = []
## Seconds until the next switch. A defeated character is replaced without waiting.
@export_range(0.0, 60.0, 0.1) var switch_time: float = 1.0

## Place of the character in the field.
var active: int = 0
var switch_cooldown: float = 0.0

# These hold old values for the active one, whose current values are in combat.
var _health: Array[float] = []
var _skill_cooldowns: Array[float] = []
var _is_over: bool = false


func _ready() -> void:
	if members.size() > MAX_MEMBERS:
		push_warning("PartyFighter: only the first %d members can play" % MAX_MEMBERS)
		members = members.slice(0, MAX_MEMBERS)
	for member: PartyMember in members:
		_health.append(member.stats.max_health)
		_skill_cooldowns.append(0.0)
	super()
	if not members.is_empty():
		_equip(0)


func health_of(place: int) -> float:
	return combat.health if place == active else _health[place]


func skill_cooldown_of(place: int) -> float:
	return combat.skill_cooldown if place == active else _skill_cooldowns[place]


func can_switch_to(place: int) -> bool:
	return (place >= 0 and place < members.size() and place != active and health_of(place) > 0.0
			and switch_cooldown <= CombatComponent.EPSILON and not combat.is_defeated()
			and combat.act != CombatComponent.Act.DODGE and not combat.elements.is_held())


## Heals a character, also one that waits or is defeated. Call it in the tick, like every change of the state.
func heal(place: int, amount: float) -> void:
	if place == active:
		combat.heal(amount)
	else:
		_health[place] = clampf(_health[place] + amount, _health[place], members[place].stats.max_health)


func _step(command: EntityCommand, delta: float) -> void:
	switch_cooldown = maxf(switch_cooldown - delta, 0.0)
	if combat.is_defeated():
		_replace_defeated()
	else:
		_is_over = false
		var pressed: int = command.actions & ~_held
		for place: int in members.size():
			if pressed & SWITCHES[place] and can_switch_to(place):
				_enter_field(place)
				break
	# After the switch, so that every cooldown runs once per tick.
	for place: int in members.size():
		if place != active:
			_skill_cooldowns[place] = maxf(_skill_cooldowns[place] - delta, 0.0)
	super(command, delta)


func _replace_defeated() -> void:
	for offset: int in range(1, members.size()):
		var place: int = (active + offset) % members.size()
		if _health[place] > 0.0:
			_is_over = false
			_enter_field(place)
			return
	if not _is_over:
		_is_over = true
		happened.emit(&"party_defeated", {})


func _enter_field(place: int) -> void:
	var from: int = active
	_health[active] = combat.health
	_skill_cooldowns[active] = combat.skill_cooldown
	_equip(place)
	switch_cooldown = switch_time
	happened.emit(&"switched", {"from": from, "to": place})


func _equip(place: int) -> void:
	active = place
	var member: PartyMember = members[place]
	stats = member.stats
	combo = member.combo
	skill = member.skill
	dodge = member.dodge
	combat.interrupt()
	combat.stats = stats
	combat.combo = combo
	combat.skill = skill
	combat.dodge = dodge
	combat.health = _health[place]
	combat.skill_cooldown = _skill_cooldowns[place]


func _export_state() -> Dictionary:
	var data: Dictionary = super()
	var saved: Array = []
	for place: int in members.size():
		saved.append({"health": health_of(place), "skill_cooldown": skill_cooldown_of(place)})
	data["party"] = {"active": active, "switch_cooldown": switch_cooldown, "over": _is_over, "members": saved}
	return data


func _restore_state(data: Dictionary) -> void:
	var party: Dictionary = data["party"]
	for place: int in mini(members.size(), party["members"].size()):
		_health[place] = party["members"][place]["health"]
		_skill_cooldowns[place] = party["members"][place]["skill_cooldown"]
	switch_cooldown = party["switch_cooldown"]
	_is_over = party["over"]
	if int(party["active"]) < members.size():
		_equip(int(party["active"]))
	super(data)
