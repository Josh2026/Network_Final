import os
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles


USDA_BASE_URL = "https://api.nal.usda.gov/fdc/v1"
USDA_API_KEY = os.getenv("USDA_API_KEY", "DEMO_KEY")
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.abspath(os.path.join(BACKEND_DIR, "..", "Frontend"))

app = FastAPI(
	title="USDA Food Data API",
	description="API for USDA FoodData Central.",
	version="1.0.0",
)

if os.path.isdir(FRONTEND_DIR):
	app.mount("/frontend", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


# Main functionality: resolve USDA API key from request override, environment variable, or fallback default.
# Example output data: "DEMO_KEY"
def _get_api_key(api_key_override: Optional[str] = None) -> str:
	api_key = api_key_override or os.getenv("USDA_API_KEY") or USDA_API_KEY
	if not api_key:
		raise HTTPException(
			status_code=500,
			detail="USDA API key is missing. Set USDA_API_KEY.",
		)
	return api_key


# Main functionality: perform a GET request to USDA FoodData Central and return parsed JSON.
# Example output data: {"totalHits": 2, "foods": [{"fdcId": 1102647, "description": "APPLE"}]}
def _usda_get(
	path: str,
	query_params: Optional[Dict[str, Any]] = None,
	api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
	params = query_params or {}
	params["api_key"] = _get_api_key(api_key_override)
	url = f"{USDA_BASE_URL}{path}?{urlencode(params)}"
	req = Request(url, method="GET")

	try:
		with urlopen(req, timeout=15) as response:
			payload = response.read().decode("utf-8")
	except HTTPError as exc:
		body = exc.read().decode("utf-8", errors="replace")
		raise HTTPException(
			status_code=exc.code,
			detail=f"USDA API error: {body}",
		) from exc
	except URLError as exc:
		raise HTTPException(status_code=502, detail=f"Unable to reach USDA API: {exc.reason}") from exc

	try:
		import json

		return json.loads(payload)
	except Exception as exc:
		raise HTTPException(status_code=502, detail="Invalid JSON returned from USDA API.") from exc


# Main functionality: redirect root URL to the frontend home page.
# Example output data: browser redirect to /frontend/home.html
@app.get("/")
def home() -> RedirectResponse:
	return RedirectResponse(url="/frontend/home.html")


# Main functionality: health check endpoint to verify the API service is up.
# Example output data: {"status": "ok", "message": "USDA Food Data API is running."}
@app.get("/health")
def health() -> Dict[str, str]:
	return {"status": "ok", "message": "USDA Food Data API is running."}


# Main functionality: search USDA foods by text query with optional pagination and data type filter.
# Example output data: {"totalHits": 125, "foods": [{"fdcId": 2346408, "description": "Apples, raw"}]}
@app.get("/foods/search")
def search_foods(
	query: str = Query(..., min_length=1, description="Food search term."),
	page_size: int = Query(10, ge=1, le=200),
	page_number: int = Query(1, ge=1),
	data_type: Optional[str] = Query(None, description="Optional USDA data type filter."),
	api_key: Optional[str] = Query(None, description="USDA API key for this request."),
) -> Dict[str, Any]:
	params: Dict[str, Any] = {
		"query": query,
		"pageSize": page_size,
		"pageNumber": page_number,
	}
	if data_type:
		params["dataType"] = data_type

	return _usda_get("/foods/search", params, api_key_override=api_key)


# Main functionality: return a paginated list of foods from USDA FoodData Central.
# Example output data: [{"fdcId": 1102647, "description": "APPLE"}, {"fdcId": 1102650, "description": "BANANA"}]
@app.get("/foods/list")
def list_foods(
	page_size: int = Query(50, ge=1, le=200),
	page_number: int = Query(1, ge=1),
	data_type: Optional[str] = Query(None, description="Optional USDA data type filter."),
	api_key: Optional[str] = Query(None, description="USDA API key for this request."),
) -> Dict[str, Any]:
	params: Dict[str, Any] = {
		"pageSize": page_size,
		"pageNumber": page_number,
	}
	if data_type:
		params["dataType"] = data_type

	return _usda_get("/foods/list", params, api_key_override=api_key)


# Main functionality: get detailed USDA food record by FDC identifier.
# Example output data: {"fdcId": 1102647, "description": "Apples, raw", "foodNutrients": [{"nutrientName": "Protein", "value": 0.26}]}
@app.get("/foods/{fdc_id}")
def get_food_by_id(
	fdc_id: int,
	api_key: Optional[str] = Query(None, description="USDA API key for this request."),
) -> Dict[str, Any]:
	return _usda_get(f"/food/{fdc_id}", api_key_override=api_key)


# Main functionality: return only nutrient-focused fields for a given food FDC identifier.
# Example output data: {"fdcId": 1102647, "description": "Apples, raw", "foodNutrients": [{"nutrientName": "Protein", "value": 0.26}], "labelNutrients": {"protein": {"value": 0.26}}}
@app.get("/foods/{fdc_id}/nutrients")
def get_food_nutrients(
	fdc_id: int,
	api_key: Optional[str] = Query(None, description="USDA API key for this request."),
) -> Dict[str, Any]:
	food_data = _usda_get(f"/food/{fdc_id}", api_key_override=api_key)
	return {
		"fdcId": food_data.get("fdcId"),
		"description": food_data.get("description"),
		"foodNutrients": food_data.get("foodNutrients", []),
		"labelNutrients": food_data.get("labelNutrients", {}),
	}


if __name__ == "__main__":
	import uvicorn

	host = os.getenv("HOST", "127.0.0.1")
	port = int(os.getenv("PORT", "8000"))
	uvicorn.run("rest_api:app", host=host, port=port, reload=True)

