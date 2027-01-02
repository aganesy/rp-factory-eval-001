extends GameTestCase
## Fights at the high camp of the demo map, where a party and its reactions should matter.

const SCENE: PackedScene = preload("res://demo/adventure/adventure.tscn")
const CINDER: int = 1


## Attacks the closest enemy without ever dodging. With [member uses_party], it uses every skill that is ready and
## then returns to the strongest character.
class Brawler:
	extends CommandSource
	var game: DemoAdventure
	var uses_party: bool = false

	func sample(_entity: SimEntity, tick: int) -> EntityCommand:
		var party: PartyFighter = game.party
		var enemy: CombatComponent = game.arena.closest_opponent(party.combat, 60.0)
		if enemy == null:
			return EntityCommand.create()
		var way: Vector3 = enemy.body.global_position - party.body().global_position
		var near_enemy: bool = Vector2(way.x, way.z).length() < 2.0
		var ready: bool = party.skill_cooldown_of(party.active) <= 0.0
		var actions: int = 0
		if tick % 2 == 0 and near_enemy:
			actions = EntityCommand.Action.SKILL if ready else EntityCommand.Action.ATTACK
		elif tick % 2 == 1 and not (uses_party and ready) and _next() != party.active:
			actions = EntityCommand.Action.SWITCH_1 << _next()
		return EntityCommand.create(Vector2.ZERO if near_enemy else Vector2.UP, actions, Vector2(atan2(-way.x, -way.z), 0.0))

	func _next() -> int:
		for place: int in game.party.members.size() if uses_party else 0:
			if game.party.skill_cooldown_of(place) <= 0.0 and game.party.health_of(place) > 0.0:
				return place
		return CINDER if game.party.health_of(CINDER) > 0.0 else game.party.active


func test_party_wins_sooner_with_reactions_and_one_character_falls() -> void:
	var with_reactions: Dictionary = await fight(true, true)
	var without: Dictionary = await fight(true, false)
	var alone: Dictionary = await fight(false, true)
	equal([with_reactions["won"], alone["won"]], [true, false])
	check(with_reactions["seconds"] < without["seconds"] * 0.85, "with reactions %s, without %s" % [with_reactions, without])


func fight(uses_party: bool, reacts: bool) -> Dictionary:
	var game: DemoAdventure = SCENE.instantiate() as DemoAdventure
	game.saves.folder = "user://fights"
	add(game)
	var place: Vector3 = Vector3(48, 6, -84)
	game.streamer.ensure_ground(place)
	game.hero.global_position = place
	if not reacts:
		game.arena.reactions = null
	var bot: Brawler = Brawler.new()
	bot.game = game
	bot.uses_party = uses_party
	game.world.set_source(game.party.id, bot)
	await ticks(2)
	var time: int = 0
	while time < 90 * 60 and game.arena.closest_opponent(game.party.combat, 60.0):
		await ticks(1)
		time += 1
		if game.party.combat.is_defeated() or not uses_party and game.party.health_of(CINDER) <= 0.0:
			game.free()
			return {"won": false, "seconds": time / 60.0}
	game.free()
	return {"won": time < 90 * 60, "seconds": time / 60.0}
