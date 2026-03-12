"""Debug: test the nearest_nodes call directly."""
import osmnx as ox
import traceback

print(f"OSMnx version: {ox.__version__}")

# Test: fetch graph and find nearest nodes
try:
    print("Fetching road graph for Baghdad...")
    G = ox.graph_from_point((33.3076, 44.3731), dist=2000, network_type="drive")
    print(f"Graph has {len(G.nodes)} nodes, {len(G.edges)} edges")
    
    print("Finding nearest node to start point...")
    start_node = ox.nearest_nodes(G, 44.3661, 33.3152)
    print(f"Start node: {start_node}")
    
    print("Finding nearest node to end point...")
    end_node = ox.nearest_nodes(G, 44.3800, 33.3000)
    print(f"End node: {end_node}")
    
    print("SUCCESS: All calls worked!")
except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()
