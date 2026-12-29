# Understanding AccessPath

Read this next to the code. The backend is about 550 lines, and `router.py` is the heart of it.

## Follow one request

1. `api.py`, `handler`: check the input. On a cold start, load the street graph into memory.
2. `service.py`, `snap`: find the junction nearest to each point.
3. `service.py`, `route`: read the live reports, giving a set of closed junctions and streets.
4. `router.py`, `Graph.route`: run A*.
5. `service.py`, `_describe`: fetch the street shapes in order and write the directions.

## A* in plain words

Dijkstra's algorithm always expands the cheapest junction found so far, so it spreads out in all directions like water. A* adds an estimate of the distance left, so it leans towards the goal. The estimate here is the straight-line distance.

A* is only guaranteed to find the best route if the estimate is **never too high**. That is why no difficulty factor may be below 1.0. If smooth asphalt cost 0.8 per metre, 100 m could cost 80 while the estimate says 100, and A* might skip the best route.

## Questions an interviewer may ask

**Why not use pgRouting or Google Maps?** The search needed its own cost rules and live closures for each request. Writing it also makes it easy to test and explain.

**How do you know the search is right?** On 400 random queries over random graphs, tests compare its cost with Dijkstra's. The benchmark does the same on 200 trips across the real city.

**Why is the graph in memory but the reports in the database?** Streets change rarely, so loading them once per Lambda instance is safe. Reports must take effect at once on every instance, so each request reads them.

**What does the spatial index do?** Without it, PostgreSQL measures the distance to every junction. The GiST index groups nearby points in nested boxes, so only a few boxes are opened.

**Why take 8 nearest points and then sort again?** The index compares in degrees. Away from the equator, a degree east is shorter than a degree north, so the nearest in degrees may not be the nearest in metres.

**What is `wheel_ok` for?** Some map pieces are islands, such as a yard reached only by steps. Starting there would always fail, so routes start only in the main connected part.

**What happens on a Lambda cold start?** It loads the graph, 0.4 s for Leipzig on my test machine, plus the time AWS needs to start the container.

**Why does reporting need a key?** One report closes a street for everybody. A public version would need user accounts and more than one person confirming.

## Exercises, easiest first

1. Change the cobblestone factor in `access.py` and compare two routes.
2. Set one factor to 0.5. Which test fails, and why does it matter?
3. Add a `stroller` profile that allows short flights of steps at a high cost.
4. Add a place picker to the app that uses the phone's location.
5. Search from both ends at once and measure how many junctions it explores.
