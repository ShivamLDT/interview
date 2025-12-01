# Pattern-Based Endpoint Discovery

## 🎯 Overview

For frameworks that we don't have parsers for (like Tryton, custom frameworks, or any unsupported framework), DevGuardian uses **pattern-based discovery** from example endpoints.

## 🔍 How It Works

### Step 1: User Provides Example Endpoints

During `devguardian init`, if your framework isn't supported or static analysis is disabled, you'll be asked to provide example endpoints:

```
📝 Example Endpoints (Pattern-Based Discovery)
   Provide 3-5 example endpoints from your API.
   Examples:
     • /api/v1/users
     • /api/v1/posts/123
     • /api/v1/users/1/posts
     • /api/v1/categories
```

### Step 2: Pattern Analysis

DevGuardian analyzes your examples to extract:

1. **Base Paths**: `/api/v1`, `/api`, `/v1`
2. **Resource Names**: `users`, `posts`, `categories`
3. **ID Patterns**: numeric (`123`), UUID, parameter (`:id`, `{id}`)
4. **Nested Resources**: `/users/:id/posts`
5. **Path Structure**: How endpoints are organized

### Step 3: Variation Generation

Based on extracted patterns, DevGuardian generates variations:

**From**: `/api/v1/users`, `/api/v1/posts/123`

**Generates**:
- `/api/v1/users`
- `/api/v1/users/1`
- `/api/v1/users/123`
- `/api/v1/posts`
- `/api/v1/posts/1`
- `/api/v1/posts/123`
- `/api/v1/categories`
- `/api/v1/categories/1`
- ... and more based on common resource names

### Step 4: Smart Probing

Only the generated variations are probed (not thousands of random paths), making discovery:
- ✅ **Fast**: ~50-200 probes instead of 6,768
- ✅ **Accurate**: Based on your actual API patterns
- ✅ **Framework-Independent**: Works for any framework

## 📋 Example Configuration

```yaml
backend:
  base_url: http://127.0.0.1:8000/
  framework:
    language: "python"
    framework: "tryton"  # Unsupported framework
    use_static_analysis: false  # Can't parse Tryton
    example_endpoints:
      - "/api/v1/users"
      - "/api/v1/posts/123"
      - "/api/v1/users/1/posts"
      - "/api/v1/categories"
```

## 🎓 Pattern Extraction Examples

### Example 1: RESTful API
**Input**:
```
/api/v1/users
/api/v1/posts/123
/api/v1/users/1/posts
```

**Extracted Patterns**:
- Base: `/api/v1`
- Resources: `users`, `posts`
- ID Pattern: numeric (`123`, `1`)
- Nested: `/users/:id/posts`

**Generated Variations**: ~50-100 endpoints

### Example 2: Custom Framework
**Input**:
```
/tryton/model/res.partner
/tryton/model/sale.order/12345
/tryton/model/account.invoice
```

**Extracted Patterns**:
- Base: `/tryton/model`
- Resources: `res.partner`, `sale.order`, `account.invoice`
- ID Pattern: numeric (`12345`)
- Structure: `/tryton/model/{resource}`

**Generated Variations**: Will discover other Tryton models automatically

### Example 3: GraphQL-like
**Input**:
```
/graphql/query/users
/graphql/mutation/createPost
/graphql/query/user/123
```

**Extracted Patterns**:
- Base: `/graphql`
- Resources: `query`, `mutation`
- Nested: `/query/{resource}`

## 🚀 Benefits

1. **Framework Independence**: Works for any framework, even custom ones
2. **Minimal Setup**: Just provide 3-5 examples
3. **Intelligent**: Learns your API's patterns
4. **Efficient**: Reduces probes by 95%
5. **Production-Ready**: Handles edge cases and variations

## 💡 Best Practices

1. **Provide Diverse Examples**: Include different types of endpoints
   - ✅ Good: `/api/users`, `/api/posts/123`, `/api/users/1/posts`
   - ❌ Bad: `/api/users`, `/api/users/1`, `/api/users/2` (too similar)

2. **Include ID Patterns**: Show how IDs are used
   - ✅ Good: `/api/posts/123`, `/api/posts/abc-123-def`
   - Shows both numeric and UUID patterns

3. **Show Nested Resources**: If your API has nested resources
   - ✅ Good: `/api/users/1/posts`, `/api/users/1/posts/5/comments`

4. **Include Base Paths**: Show versioning or prefixes
   - ✅ Good: `/api/v1/users`, `/api/v2/users`

## 🔧 Advanced Usage

You can also provide example endpoints in the config file directly:

```yaml
backend:
  framework:
    example_endpoints:
      - "/api/v1/users"
      - "/api/v1/posts/123"
      - "/api/v1/users/1/posts"
      - "/api/v1/categories"
      - "/api/v1/products/{id}"
```

The system will automatically:
1. Analyze patterns
2. Generate variations
3. Probe intelligently
4. Discover all similar endpoints

