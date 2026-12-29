# AccessPath

Walking directions that a wheelchair can actually use. AccessPath avoids steps, narrow gates, steep slopes and rough ground, and changes its routes when someone reports a broken elevator or a missing curb ramp.

*This is a rebuild of an earlier project of mine whose code was lost. Every number below was measured on this version.*

On the sample map of Leipzig, **the shortest walking route was unusable by wheelchair for 345 of 500 random trips**. The accessible route was typically only 3% longer.

## How it works

```mermaid
flowchart LR
  O[OpenStreetMap file] -->|importer| P[(PostGIS)]
  P -->|streets, on start| L[Lambda: A* search]
  P -->|live reports, every request| L
  M[Expo app] --> G[API Gateway] --> L
```

- **A\* search, written from scratch.** Each street costs its length times a difficulty factor: 1.0 for smooth asphalt, 2.5 for cobblestones, impassable for steps. The tests check its answers against Dijkstra's algorithm.
- **Live reports.** A reported elevator, curb or path is closed for the next request, then reopens when the report expires. Filing one needs a key.
- **Honest answers.** If no accessible route exists, it says so instead of returning a bad one.
- **Mobile app** in React Native, built with WCAG 2.1 AA in mind: labelled controls, strong contrast, large touch targets, status changes read aloud, written directions beside the drawing.

## Run it

You need Docker.

```sh
# PowerShell: $env:DB_PASSWORD="dev"; $env:REPORT_KEY="dev"
export DB_PASSWORD=dev REPORT_KEY=dev
docker compose up --build --detach
```

Then open http://localhost:8020/route?from=51.3445,12.3815&to=51.3388,12.3806 and add `&profile=walking` to compare.

For the app, with [Node.js](https://nodejs.org) 22:

```sh
cd mobile
npm install
npm run web
```

To use another city, download its `.osm.pbf` file and run `python -m accesspath.importer city.osm.pbf` with `DATABASE_URL` set.

## API

| Request | What it does |
|---|---|
| `GET /route?from=lat,lon&to=lat,lon&profile=wheelchair` | Route, written steps and GeoJSON line. The other profile is `walking`. |
| `GET /reports` | Problems reported and not yet expired |
| `POST /reports` | Files one, with header `X-Report-Key`. Body: `{"kind": "elevator_outage", "lat": 51.34, "lon": 12.37}`. Other kinds: `missing_curb_ramp`, `blocked_path`. |

## Results

Measured with `python bench/run.py` on a shared 2-core cloud VM that also ran the database. The map has 61,480 junctions and 82,396 street segments. The full report is in `bench/results/leipzig.json`.

| Test | Result |
|---|---|
| Whole route request, 500 random trips across the city | 25 ms at p50, 81 ms at p95, 136 ms at p99 |
| A\* against Dijkstra, 200 trips | Same cost every time; 17 ms against 78 ms at p50, exploring 77% fewer junctions |
| Finding the nearest street with the spatial index | 0.25 ms, against 22 ms without it |
| Loading the city into memory on a cold start | 0.4 s |

Requests were run through the Lambda handler on that machine, so these times leave out the network.

## Tests

```sh
docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgis/postgis:16-3.4
pip install -e ".[dev]"
pytest
```

CI also runs the full Docker stack and checks that the Lambda image returns the same route.

## Deploy to AWS

`template.yaml` describes the Lambda function and its HTTP API. You need the [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/), Docker, and a PostgreSQL database with PostGIS that Lambda can reach. Import a map into it first.

```sh
sam build
sam deploy --guided
```

The template passes validation, but I have not deployed this version to AWS yet.

## Known limits

- A route is only as good as the map. The sample file has no curb data, so missing curb ramps are known only from reports. Do not rely on this for real travel.
- Slopes count only where the map gives a percentage.
- Each Lambda instance holds the whole city in memory. A country would need the map split into regions.
- Importing a map again deletes the reports.
- The app offers five fixed places in Leipzig and has not been through a formal accessibility audit.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License.
