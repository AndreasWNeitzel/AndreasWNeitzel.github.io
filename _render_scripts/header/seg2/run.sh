# one Blender process per call, through the shared GPU lock
REPO=/home/aneitzel/projects/AndreasWNeitzel.github.io
cd $REPO && CYCLES_DEVICE=GPU flock $REPO/_local/renders/gpu.lock uv run --python 3.11 --with bpy==4.2.0 --with h5py python figures/heroes/blender_star_cutaway.py "$@"
