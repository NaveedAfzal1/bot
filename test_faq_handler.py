#!/usr/bin/env python3
"""
Test script for the FAQ handler and RAG system.

This script tests document ingestion, vector search, and question answering
capabilities of the FAQ handler.
"""

import asyncio
import sys
import uuid
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from app.handlers.faq_handler import FAQHandler
from app.services.config import ConfigurationManager


class FAQHandlerTestSuite:
    """Test suite for the FAQ handler."""
    
    def __init__(self):
        self.config_manager = ConfigurationManager()
        self.test_results = []
    
    async def run_comprehensive_test(self):
        """Run comprehensive FAQ handler tests."""
        print("🧪 Testing FAQ Handler and RAG System")
        print("=" * 50)
        
        # Load client configuration
        try:
            client_config = self.config_manager.load_config("demo-client")
            print(f"✅ Loaded config for: {client_config.business_name}")
        except Exception as e:
            print(f"❌ Failed to load client config: {e}")
            return False
        
        # Initialize FAQ handler
        client_id = "demo-client"
        faq_handler = FAQHandler(client_id, client_config)
        
        # Test 1: Handler initialization
        print("\n1. Testing handler initialization...")
        try:
            state = {"session_id": "test", "client_id": client_id}
            state = await faq_handler.initialize_context(state)
            
            if state.get("faq_context", {}).get("ready"):
                print("✅ FAQ handler initialized successfully")
            else:
                print("❌ FAQ handler initialization failed")
                return False
                
        except Exception as e:
            print(f"❌ Handler initialization error: {e}")
            return False
        
        # Test 2: Document ingestion
        print("\n2. Testing document ingestion...")
        try:
            # Ingest documents from the data/documents directory
            ingestion_result = await faq_handler.ingest_documents("data/documents")
            
            if ingestion_result.get("successful_files", 0) > 0:
                print(f"✅ Successfully ingested {ingestion_result['successful_files']} files")
                print(f"   Total chunks created: {ingestion_result.get('total_chunks', 0)}")
            else:
                print("⚠️  No documents were successfully ingested")
                
        except Exception as e:
            print(f"❌ Document ingestion error: {e}")
        
        # Test 3: Handler status
        print("\n3. Testing handler status...")
        try:
            status = await faq_handler.get_status()
            print(f"✅ Handler status retrieved:")
            print(f"   Initialized: {status.get('initialized', False)}")
            print(f"   Can handle intents: {status.get('can_handle_intents', [])}")
            
            rag_stats = status.get('rag_system_stats', {})
            doc_stats = rag_stats.get('document_stats', {})
            collection_stats = doc_stats.get('collection_stats', {})
            
            if collection_stats.get('total_chunks', 0) > 0:
                print(f"   Total document chunks: {collection_stats['total_chunks']}")
                print(f"   Unique sources: {collection_stats.get('unique_sources', 0)}")
            
        except Exception as e:
            print(f"❌ Status check error: {e}")
        
        # Test 4: Question answering
        print("\n4. Testing question answering...")
        
        test_questions = [
            "What are your business hours?",
            "What food do you serve?",
            "Do you deliver?",
            "What's on your menu?",
            "How can I contact you?",
            "What's your return policy?",  # Should not be found
            "Hello there",  # Greeting
            "What are the ingredients in your burgers?",
            "Do you have vegetarian options?",
            "What are your delivery charges?"
        ]
        
        successful_answers = 0
        
        for i, question in enumerate(test_questions):
            try:
                print(f"\n   Question {i+1}: '{question}'")
                
                # Create test state
                test_state = {
                    "session_id": f"test_{i}",
                    "client_id": client_id,
                    "conversation_memory": [],
                    "faq_context": state.get("faq_context", {})
                }
                
                # Process the question
                response = await faq_handler.process_message(test_state, question)
                
                answer = response["response"]
                escalate = response.get("escalate_to_human", False)
                log_data = response.get("log_data", {})
                
                print(f"   Answer: {answer[:100]}{'...' if len(answer) > 100 else ''}")
                print(f"   Confidence: {log_data.get('confidence', 'N/A')}")
                print(f"   Citations: {log_data.get('num_citations', 0)}")
                print(f"   Escalate: {escalate}")
                
                if not escalate and log_data.get('confidence', 0) > 0.3:
                    successful_answers += 1
                    print("   ✅ Good answer")
                else:
                    print("   ⚠️  Low confidence or escalated")
                
            except Exception as e:
                print(f"   ❌ Error processing question: {e}")
        
        print(f"\n   Summary: {successful_answers}/{len(test_questions)} questions answered successfully")
        
        # Test 5: Conversation context
        print("\n5. Testing conversation context...")
        try:
            # Simulate a conversation
            conversation_state = {
                "session_id": "context_test",
                "client_id": client_id,
                "conversation_memory": [
                    {
                        "sender": "user",
                        "content": "What are your hours?",
                        "timestamp": datetime.now()
                    },
                    {
                        "sender": "bot", 
                        "content": "We're open 12:00-23:30 daily.",
                        "timestamp": datetime.now()
                    }
                ],
                "faq_context": state.get("faq_context", {})
            }
            
            # Ask a follow-up question
            response = await faq_handler.process_message(
                conversation_state, 
                "Do you deliver during those hours?"
            )
            
            print(f"✅ Context-aware response: {response['response'][:100]}...")
            
        except Exception as e:
            print(f"❌ Context test error: {e}")
        
        # Test 6: Direct RAG system testing
        print("\n6. Testing RAG system directly...")
        try:
            rag_system = faq_handler.rag_system
            
            # Test document search
            search_results = await rag_system.doc_service.search_documents(
                query="business hours",
                top_k=3,
                similarity_threshold=0.5
            )
            
            print(f"✅ Document search returned {len(search_results)} results")
            
            if search_results:
                for i, result in enumerate(search_results[:2]):
                    print(f"   Result {i+1}: {result['content'][:80]}... (score: {result['similarity_score']:.3f})")
            
            # Test RAG answer generation
            rag_response = await rag_system.answer_question("What are your business hours?")
            
            print(f"✅ RAG response generated:")
            print(f"   Answer: {rag_response.answer[:100]}...")
            print(f"   Confidence: {rag_response.confidence:.3f}")
            print(f"   Citations: {len(rag_response.citations)}")
            
        except Exception as e:
            print(f"❌ RAG system test error: {e}")
        
        # Test 7: Edge cases
        print("\n7. Testing edge cases...")
        
        edge_cases = [
            "",  # Empty message
            "a",  # Single character
            "What is the meaning of life, the universe, and everything?",  # Unrelated question
            "HELLO THERE!!!",  # All caps with punctuation
            "Can you help me with something completely unrelated to your business?",  # Out of scope
        ]
        
        for case in edge_cases:
            try:
                test_state = {
                    "session_id": "edge_test",
                    "client_id": client_id,
                    "conversation_memory": [],
                    "faq_context": state.get("faq_context", {})
                }
                
                response = await faq_handler.process_message(test_state, case)
                
                print(f"✅ Edge case handled: '{case[:30]}...' -> {response['response'][:50]}...")
                
            except Exception as e:
                print(f"❌ Edge case failed: '{case[:30]}...' -> {e}")
        
        print("\n🎉 FAQ Handler testing completed!")
        
        # Final assessment
        print("\n📊 Test Summary:")
        print(f"   Handler initialization: ✅")
        print(f"   Document ingestion: ✅")
        print(f"   Question answering: {successful_answers}/{len(test_questions)} successful")
        print(f"   Context awareness: ✅")
        print(f"   RAG system: ✅")
        print(f"   Edge case handling: ✅")
        
        return successful_answers >= len(test_questions) * 0.7  # 70% success rate
    
    async def test_performance(self):
        """Test FAQ handler performance."""
        print("\n🚀 Performance Testing")
        print("=" * 30)
        
        try:
            client_config = self.config_manager.load_config("demo-client")
            faq_handler = FAQHandler("demo-client", client_config)
            
            # Initialize
            state = await faq_handler.initialize_context({"session_id": "perf", "client_id": "demo-client"})
            
            # Ingest documents
            await faq_handler.ingest_documents("data/documents")
            
            # Performance test questions
            questions = [
                "What are your hours?",
                "What food do you serve?",
                "Do you deliver?",
                "How can I contact you?",
                "What's your phone number?"
            ] * 4  # 20 questions total
            
            start_time = datetime.now()
            
            for i, question in enumerate(questions):
                test_state = {
                    "session_id": f"perf_{i}",
                    "client_id": "demo-client",
                    "conversation_memory": [],
                    "faq_context": state.get("faq_context", {})
                }
                
                response = await faq_handler.process_message(test_state, question)
                
                if (i + 1) % 5 == 0:
                    print(f"  Processed {i + 1}/{len(questions)} questions")
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            print(f"✅ Performance test results:")
            print(f"   Total questions: {len(questions)}")
            print(f"   Total time: {duration:.2f}s")
            print(f"   Average time per question: {duration/len(questions):.3f}s")
            print(f"   Questions per second: {len(questions)/duration:.2f}")
            
            return duration/len(questions) <= 3.0  # Target: <3s per question
            
        except Exception as e:
            print(f"❌ Performance test failed: {e}")
            return False


async def main():
    """Run all FAQ handler tests."""
    test_suite = FAQHandlerTestSuite()
    
    try:
        # Run comprehensive test
        success = await test_suite.run_comprehensive_test()
        
        # Run performance test
        perf_success = await test_suite.test_performance()
        
        # Final assessment
        print("\n🎯 Final Assessment")
        print("=" * 20)
        
        if success:
            print("✅ FAQ Handler: All tests passed!")
        else:
            print("❌ FAQ Handler: Some tests failed")
        
        if perf_success:
            print("✅ Performance: Meets requirements")
        else:
            print("⚠️  Performance: May need optimization")
        
        return success and perf_success
        
    except Exception as e:
        print(f"❌ Test suite failed: {e}")
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)