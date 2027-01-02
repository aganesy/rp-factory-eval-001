extends DemoStation
## A thorn field and a spring, to try what happens when characters are defeated and healed.


func setup(world: SimWorld, hero: CharacterBody3D) -> void:
	var party: PartyFighter = hero.get_node("Motor") as PartyFighter
	($Hud/Party as PartyBar).party = party
	for field: HealthField in [$Thorns/Field, $Spring/Field]:
		field.party = party
		world.register(field)
