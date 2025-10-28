#!/usr/bin/env python3
"""
Demo script for testing the unified customer support bot.
"""

import asyncio
import sys
import uuid
from typing import Optional
import httpx
import json


class BotDemo:
    """Demo client for testing the unified bot."""
    
    def __init__(self, base_url: str = "http://localhost:8000", client_id: str = "demo-client"):
        self.base_url = base_url
        self.client_id = client_id
        self.session_id = str(uuid.uuid4())
        self.user_id = f"demo_user_{uuid.uuid4().hex[:8]}"
    
    async def send_message(self, message: str) -> dict:
        """Send a message to the bot and get response."""
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{self.base_url}/chat/{self.client_id}",
                    json={
                        "message": message,
                        "session_id": self.session_id,
                        "user_id": self.user_id
                    },
                    timeout=30.0
                )
                response.raise_for_status()
                return response.json()
            except httpx.RequestError as e:
                return {"error": f"Request failed: {e}"}
            except httpx.HTTPStatusError as e:
                return {"error": f"HTTP error {e.response.status_code}: {e.response.text}"}
    
    async def check_health(self) -> dict:
        """Check bot system health."""
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(f"{self.base_url}/health", timeout=10.0)
                response.raise_for_status()
                return response.json()
            except Exception as e:
                return {"error": f"Health check failed: {e}"}
    
    async def interactive_mode(self):
        """Run interactive demo mode."""
        print("🤖 Unified Customer Support Bot - Interactive Demo")
        print("=" * 50)
        print(f"Session ID: {self.session_id}")
        print(f"Client ID: {self.client_id}")
        print("Type 'quit' to exit, 'health' to check system status")
        print()
        
        while True:
            try:
                user_input = input("You: ").strip()
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("👋 Goodbye!")
                    break
                
                if user_input.lower() == 'health':
                    health = await self.check_health()
                    print(f"🏥 Health: {json.dumps(health, indent=2)}")
                    continue
                
                if not user_input:
                    continue
                
                print("🤖 Bot: Thinking...")
                response = await self.send_message(user_input)
                
                if "error" in response:
                    print(f"❌ Error: {response['error']}")
                else:
                    print(f"🤖 Bot: {response.get('response', 'No response')}")
                    
                    # Show additional info if available
                    if response.get('intent'):
                        print(f"   Intent: {response['intent']}")
                    if response.get('handler'):
                        print(f"   Handler: {response['handler']}")
                
                print()
                
            except KeyboardInterrupt:
                print("\n👋 Goodbye!")
                break
            except Exception as e:
                print(f"❌ Error: {e}")
    
    async def single_message_demo(self, message: str):
        """Send a single message and show response."""
        print("🤖 Unified Customer Support Bot - Single Message Demo")
        print("=" * 50)
        print(f"Message: {message}")
        print()
        
        # Check health first
        health = await self.check_health()
        if "error" in health:
            print(f"❌ System not available: {health['error']}")
            return
        
        print("✅ System healthy, sending message...")
        
        response = await self.send_message(message)
        
        if "error" in response:
            print(f"❌ Error: {response['error']}")
        else:
            print(f"🤖 Response: {response.get('response', 'No response')}")
            print(f"   Session ID: {response.get('session_id', 'Unknown')}")
            print(f"   Intent: {response.get('intent', 'Unknown')}")
            print(f"   Handler: {response.get('handler', 'Unknown')}")


async def main():
    """Main demo function."""
    demo = BotDemo()
    
    if len(sys.argv) > 1:
        # Single message mode
        message = " ".join(sys.argv[1:])
        await demo.single_message_demo(message)
    else:
        # Interactive mode
        await demo.interactive_mode()


if __name__ == "__main__":
    asyncio.run(main())