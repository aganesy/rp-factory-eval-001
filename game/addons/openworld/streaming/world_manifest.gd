class_name WorldManifest
extends Resource
## Describes a world as a grid of chunk scenes.
##
## Chunk (x, z) covers a square around [code](x, 0, z) * chunk_size[/code]. The origin of its scene is
## the centre of that square, and the root of the scene is a [Node3D].

## Length of the sides of a chunk in metres. All chunk scenes must be built for it.
@export_range(1.0, 4096.0, 1.0, "or_greater") var chunk_size: float = 64.0
## Scene file of each chunk. These are paths, because references would load the whole world at once.
## Places without an entry stay empty.
@export var chunks: Dictionary[Vector2i, String] = {}


func key_at(position: Vector3) -> Vector2i:
	return Vector2i(floori(position.x / chunk_size + 0.5), floori(position.z / chunk_size + 0.5))


func centre_of(key: Vector2i) -> Vector3:
	return Vector3(key.x, 0.0, key.y) * chunk_size


## Returns the chunks that exist within [param margin] metres of a position, measured per axis.
func keys_near(position: Vector3, margin: float) -> Array[Vector2i]:
	var reach: Vector3 = Vector3(margin, 0.0, margin)
	return keys_between(key_at(position - reach), key_at(position + reach))


func keys_between(from: Vector2i, to: Vector2i) -> Array[Vector2i]:
	var found: Array[Vector2i] = []
	for x: int in range(from.x, to.x + 1):
		for z: int in range(from.y, to.y + 1):
			if chunks.has(Vector2i(x, z)):
				found.append(Vector2i(x, z))
	return found
