from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from collections import defaultdict
from time import time

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, calls: int = 100, period: int = 60):
        super().__init__(app)
        self.calls = calls
        self.period = period
        self.cache = defaultdict(list)
    
    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host
        now = time()
        
        # Clean old entries
        self.cache[client_ip] = [
            timestamp for timestamp in self.cache[client_ip]
            if now - timestamp < self.period
        ]
        
        # Check rate limit
        if len(self.cache[client_ip]) >= self.calls:
            raise HTTPException(status_code=429, detail="Too many requests")
        
        self.cache[client_ip].append(now)
        response = await call_next(request)
        return response
