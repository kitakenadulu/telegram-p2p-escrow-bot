"""Test runner for the escrow bot."""

import sys
import os
import pytest

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def run_tests():
    """Run all tests."""
    print("Running escrow bot tests...")
    
    # Run tests
    result = pytest.main([
        "tests/",
        "-v",
        "--tb=short"
    ])
    
    if result == 0:
        print("\n✅ All tests passed!")
    else:
        print(f"\n❌ {result} test(s) failed!")
    
    return result

if __name__ == "__main__":
    exit(run_tests())
