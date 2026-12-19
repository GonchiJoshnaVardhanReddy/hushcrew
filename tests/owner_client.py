"""Act as a consenting owner in fixtures. Negative tests send the raw requests directly."""
def submit(client, action, data, headers=None):
    headers = dict(headers or {})
    response = client.post("/api/"+action, json=data, headers=headers)
    if response.status_code == 428:
        challenge = response.json()
        assert challenge["summary"] and challenge["expiresIn"] == 90
        headers["X-Hushcrew-Approval"] = challenge["approval"]
        response = client.post("/api/"+action, json=data, headers=headers)
    return response
