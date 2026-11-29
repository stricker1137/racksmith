# Racksmith

Design a wooden storage rack around your available space, HDX totes, open shelves, and a plywood worktop. The browser configurator, drawings, material estimates, and CSV downloads run without FreeCAD. An optional private FreeCAD worker produces FCStd and STEP solids.

## Run locally

With [Docker Compose](https://docs.docker.com/compose/):

~~~sh
docker compose up --build
~~~

Open [localhost:3000](http://localhost:3000). The Python API and its interactive documentation are at [localhost:8000/docs](http://localhost:8000/docs). To include CAD exports:

~~~sh
docker compose --profile cad up --build
~~~

Compose uses defaults for local development. Copy [.env.example](.env.example) to `.env` to override them. To test on a phone on the same network, use the workstation’s LAN address in `NEXT_PUBLIC_API_URL` and add its frontend origin to `RACKSMITH_ORIGINS` before rebuilding the frontend. Open the frontend address on your phone.

### Develop without Docker

Use Python 3.11+ and Node.js 24 LTS. From the repository root:

~~~sh
python -m venv .venv
# Activate .venv using your shell.
# PowerShell: .venv\Scripts\Activate.ps1
# Bash: source .venv/bin/activate
python -m pip install -r backend/requirements.txt pytest
python -m uvicorn racksmith.api:app --app-dir backend --port 8000
~~~

In another terminal:

~~~sh
cd frontend
npm ci
npm run dev
~~~

Use the default 12-tote rack as a starting point. On a phone, select **HDX 57 gallon**, enter **6** totes, and set available depth to **51 in**. The resulting rack is **47 7/8 in** deep. The preview supports drag-to-orbit, pinch-to-zoom, fixed views, and part selection.

Turn on **Include plywood worktop** to fit the top to the available space and storage. Finished worktop depth includes the coverage over the rear braces. **Refit worktop** recovers from incompatible manual dimensions. If the top needs to sit high to retain every tote, **Fit a lower bench** shows how many will fit under a lower work surface.

Mixed-rack shelves follow the front-to-back dimension of the totes in the selected orientation. Enter a shallower **Shelf depth** to override it, or choose **Match tote depth** to return to automatic sizing. Enter the saw kerf in decimal inches, including zero, in either cutting-plan tab.

## Tests

From the repository root:

~~~sh
python -m pytest
docker compose --profile cad config --quiet
~~~

From `frontend`:

~~~sh
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
~~~

Playwright starts its own API and web servers unless they are already running locally. The suite covers desktop Chromium and an iPhone 14 viewport using Chromium touch emulation. For a system Chrome installation, set `RACKSMITH_BROWSER_CHANNEL=chrome`. If your Python executable is outside the shell path, set `RACKSMITH_TEST_PYTHON` to its absolute path.

The CAD integration tests are enabled by setting `RACKSMITH_FREECAD_PYTHON` to a Python executable that imports both `FreeCAD` and `Part`. On Windows this can be the `python.exe` bundled in FreeCAD’s `bin` folder. The tests open the exported FCStd and STEP files under FreeCAD and check the solids, volumes, assembly grouping, orientation, and dimensions against the manifest. To run them in the Linux container:

~~~sh
docker build -f cad-worker/Dockerfile --target test -t racksmith-cad-test .
docker run --rm racksmith-cad-test
~~~

## Architecture

- [Schema](backend/racksmith/schema.py) validates inches at the API boundary. [Geometry](backend/racksmith/geometry.py) converts to millimeters, evaluates layouts, and emits the authoritative parts manifest. Part IDs identify one physical member each. Position is the center, with width along +X, height along +Y, and depth from the open front along +Z. Rotations use radians in intrinsic XYZ order.
- [Viewer](frontend/src/viewer/scene.tsx) renders the same positions, dimensions, and rotations as instanced WebGL solids, with the view axis reflected to put the front at positive browser Z.
- [Materials](backend/racksmith/materials.py) groups physical wood parts and generates a shopping list, heuristic cutting-stock comparisons, and guillotine-style plywood layouts. The plans account for kerf and expose unplaced parts. Lumber prices and hardware quantities are estimates.
- [API](backend/racksmith/api.py) serves design, materials, CSV, and PDF independently of the CAD worker. The API forwards validated manifests to the [private CAD worker](cad-worker/service.py), which checks that they match the canonical design and runs [the FreeCAD builder](cad-worker/build.py) in a timed subprocess with a dedicated temporary directory and limited concurrency. The two CAD formats contain valid solids, with Z up in CAD coordinates.
- [PDF drawings](backend/racksmith/pdf.py) project manifest geometry into isometric, front, right, and top views. Cabinet and tote shapes are modeled as measured rectangular envelopes. For the FCStd file, Racksmith stores the source configuration in **Racksmith configuration → ConfigurationJSON**. Save it as JSON and reopen it in Racksmith to change the design and regenerate the solids.

Use measured body and lip dimensions before cutting. Preset overall dimensions are starting values from the supplied reference. Preset body and lip figures are fit estimates, entered separately from the overall dimensions. Square-ended rear braces fasten against the rear post faces. Fastener and anchoring counts are planning allowances. Choose connections and anchoring for the actual installation and expected loads.

### Add a preset or extend geometry

Edit [totes.json](backend/racksmith/totes.json). Use a distinct key containing lowercase letters, digits, or hyphens. Include overall width, depth, and height, body and lip spans on both axes, the total slide clearance, and the height above the supporting lip, all in inches. The API serves this data to the browser at `/v1/presets`. Use `measurement_status: "estimate"` for provisional measurements.

New members belong in `build_manifest`. Assign each a stable ID, assembly, material, dimensions, center, rotation, cut size, and structural function. Put the layout arithmetic in Python and add coverage for bounds, physical contact or clearances, and stock fit. Downstream consumers use the manifest rather than recalculating geometry.

## Deploy

The [Render Blueprint](render.yaml) configures the static frontend at `racksmith3d.com`, FastAPI at `api.racksmith3d.com`, and a private FreeCAD service. It generates the shared CAD token in Render. The API and CAD services use paid compute plans. To launch without CAD exports, remove the private service, the API’s CAD host reference, and the shared environment group before deploying.

1. In Render, connect the Racksmith GitHub repository and select the branch containing the launch Blueprint. Review the services and compute plans before deploying. [Render Blueprint setup](https://render.com/docs/infrastructure-as-code)
2. When Render assigns the services their hostnames, use the exact targets it displays. In the Cloudflare DNS zone for `racksmith3d.com`, create the records below with proxy status **DNS only** during certificate verification. [Render’s Cloudflare instructions](https://render.com/docs/configure-cloudflare-dns)

   | Type | Name | Target |
   | --- | --- | --- |
   | CNAME | `api` | The FastAPI service’s Render hostname |
   | CNAME | `@` | The static frontend’s Render hostname |
   | CNAME | `www` | The static frontend’s Render hostname |

3. Verify the API domain in Render first. Confirm that `https://api.racksmith3d.com/healthz` returns `{"status":"ok"}`, then verify the frontend domains. Render handles TLS and redirects `www` to the root domain. [Render custom domains](https://render.com/docs/custom-domains)
4. Open the site over HTTPS. Check that the default rack loads, that a tote or workbench change updates the 3D model, and that PDF and CSV downloads work. If CAD is enabled, download both FCStd and STEP.

For another hosting provider:

1. Build `backend/Dockerfile` from the repository root and expose port 8000 through HTTPS. Use `/healthz` for the health check.
2. Build the frontend with `NEXT_PUBLIC_API_URL` set to the public API origin and publish `frontend/out`. The frontend container works as an alternative static host.
3. Optionally deploy `cad-worker/Dockerfile` to an internal network on port 8100. Set `RACKSMITH_CAD_URL` on the API and the same randomly generated `RACKSMITH_CAD_TOKEN` on both services. The worker requires writable temporary storage and no public ingress.
4. Keep the API request timeout longer than the worker’s subprocess timeout. The API enforces a per-client and global CAD quota per process. For multiple API replicas or a reverse proxy, enforce a shared rate limit at the edge and configure trusted proxy IPs for correct client identity.

The original HTML was used as a functional reference. Racksmith is distributed under the [MIT License](LICENSE).
