# Installing Semantic Search Dependencies

## Issue
Semantic search requires LangChain dependencies that may not be installed in your virtual environment.

## Solution

### Option 1: Install in Your Test Project's Virtual Environment

If you're running tests from a different project (like `C:\Users\LDT\test\First_project`), you need to install dependencies there:

```bash
cd C:\Users\LDT\test\First_project
pip install langchain langchain-openai langchain-community chromadb openai
```

### Option 2: Install in DevGuardian's Virtual Environment

If you're developing DevGuardian itself, install in the dev guardian project:

```bash
cd "C:\Users\LDT\dev guardian"
pip install langchain langchain-openai langchain-community chromadb openai
```

### Option 3: Install Globally (Not Recommended)

```bash
pip install langchain langchain-openai langchain-community chromadb openai
```

## Verify Installation

Test if dependencies are available:

```bash
python -c "from langchain_openai import OpenAIEmbeddings; from langchain_community.vectorstores import Chroma; import chromadb; print('✓ All dependencies available')"
```

## Required Packages

- `langchain>=0.1.0` - Core LangChain library
- `langchain-openai>=0.0.5` - OpenAI integration for embeddings
- `langchain-community>=0.0.20` - Community integrations (ChromaDB)
- `chromadb>=0.4.0` - Vector database
- `openai>=1.12.0` - OpenAI API client

## After Installation

Once installed, semantic search will:
1. Index your codebase on first run
2. Store embeddings in `.devguardian/vector_db/`
3. Use semantic search to find endpoints
4. Show logs like:
   ```
   INFO - OpenAI API key found. Initializing semantic search...
   INFO - Indexing codebase for semantic search...
   INFO - Found X endpoints from semantic search
   ```

