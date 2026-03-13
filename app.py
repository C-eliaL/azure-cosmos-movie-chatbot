#初始化您的用戶端連線
#使用 Azure Cosmos DB 的 Python SDK 建立 Cosmos DB 的用戶端連線。
# Import the required libraries
import time
import json
import uuid
import urllib 
import ijson
import zipfile
from dotenv import dotenv_values
from openai import AzureOpenAI
from azure.core.exceptions import AzureError
from azure.cosmos import ThroughputProperties, PartitionKey, exceptions
from time import sleep
import gradio as gr
import random

# Cosmos DB imports
from azure.cosmos import CosmosClient

# Load configuration from .env file
config = dotenv_values()

cosmos_conn = config['cosmos_uri']
cosmos_key = config['cosmos_key']
cosmos_database = config['cosmos_database_name']
cosmos_collection = config['cosmos_container_name']
cosmos_vector_property = config['cosmos_vector_property_name']
comsos_cache_db = config['cosmos_cache_database_name']
cosmos_cache = config['cosmos_cache_container_name']

# Create the Azure Cosmos DB for NoSQL async client for faster data loading
cosmos_client = CosmosClient(url=cosmos_conn, credential=cosmos_key)

openai_endpoint = config['openai_endpoint']
openai_key = config['openai_key']
openai_api_version = config['openai_api_version']
openai_embeddings_deployment = config['openai_embeddings_deployment']
openai_embeddings_dimensions = int(config['openai_embeddings_dimensions'])
openai_completions_deployment = config['openai_completions_deployment']

# Create the OpenAI client
openai_client = AzureOpenAI(azure_endpoint=openai_endpoint, api_key=openai_key, api_version=openai_api_version)

###使用向量索引政策建立資料庫和容器
db = cosmos_client.create_database_if_not_exists(cosmos_database)

# Create the vector embedding policy to specify vector details
vector_embedding_policy = {
    "vectorEmbeddings": [ 
        { 
            "path":"/" + cosmos_vector_property,
            "dataType":"float32",
            "distanceFunction":"cosine",
            "dimensions":openai_embeddings_dimensions
        }, 
    ]
}

# Create the vector index policy to specify vector details
indexing_policy = {
    "includedPaths": [ 
    { 
        "path": "/*" 
    } 
    ], 
    "excludedPaths": [ 
    { 
        "path": "/\"_etag\"/?",
        "path": "/" + cosmos_vector_property + "/*",
    } 
    ], 
    "vectorIndexes": [ 
        {
            "path": "/"+cosmos_vector_property, 
            "type": "quantizedFlat" 
        }
    ]
} 

# Create the data collection with vector index (note: this creates a container with an autoscale limit of 20,000 RUs to allow fast data load)
try:
    movies_container = db.create_container_if_not_exists(id=cosmos_collection, 
                                                  partition_key=PartitionKey(path='/id'),
                                                  indexing_policy=indexing_policy, 
                                                  vector_embedding_policy=vector_embedding_policy)
                                                #   offer_throughput=ThroughputProperties(auto_scale_max_throughput=20000)) 
    print('Container with id \'{0}\' created'.format(movies_container.id)) 

except exceptions.CosmosHttpResponseError: 
    raise 

# Create the cache collection with vector index
try:
    cache_container = db.create_container_if_not_exists(id=cosmos_cache, 
                                                  partition_key=PartitionKey(path='/id'), 
                                                  indexing_policy=indexing_policy,
                                                  vector_embedding_policy=vector_embedding_policy)
                                                #   offer_throughput=ThroughputProperties(auto_scale_max_throughput=2000)) 
    print('Container with id \'{0}\' created'.format(cache_container.id)) 

except exceptions.CosmosHttpResponseError: 
    raise


###使用 OpenAI 的 embeddings 模型生成向量
from tenacity import retry, stop_after_attempt, wait_random_exponential 
import logging

@retry(wait=wait_random_exponential(min=2, max=300), stop=stop_after_attempt(20))
def generate_embeddings(text):
    try:        
        response = openai_client.embeddings.create(
            input=text,
            model=openai_embeddings_deployment,
            dimensions=openai_embeddings_dimensions
        )
        embeddings = response.model_dump()
        return embeddings['data'][0]['embedding']
    except Exception as e:
        # Log the exception with traceback for easier debugging
        logging.error("An error occurred while generating embeddings.", exc_info=True)
        raise


# Unzip the data file 從 JSON 檔案載入資料
with zipfile.ZipFile("MovieLens-4489-256D.zip", 'r') as zip_ref:
    zip_ref.extractall("Data")
zip_ref.close()

# Load the data file
data = []
with open('MovieLens-4489-256D.json', 'r') as d:
    data = json.load(d)

# View the number of documents in the data (4489)
len(data)

###將資料插入到 Cosmos DB
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

async def insert_data():
    start_time = time.time()  # Record the start time
    
    counter = 0
    tasks = []
    max_concurrency = 4  # Adjust this value to control the level of concurrency
    semaphore = asyncio.Semaphore(max_concurrency)
    print("Starting doc load, please wait...")
    
    def upsert_item_sync(obj):
        movies_container.upsert_item(body=obj)
    
    async def upsert_object(obj):
        nonlocal counter
        async with semaphore:
            await asyncio.get_event_loop().run_in_executor(None, upsert_item_sync, obj)
            # Progress reporting
            counter += 1
            if counter % 100 == 0:
                print(f"Sent {counter} documents for insertion into collection.")
    
    for obj in data:
        tasks.append(asyncio.create_task(upsert_object(obj)))
    
    # Run all upsert tasks concurrently within the limits set by the semaphore
    await asyncio.gather(*tasks)
    
    end_time = time.time()  # Record the end time
    duration = end_time - start_time  # Calculate the duration
    print(f"All {counter} documents inserted!")
    print(f"Time taken: {duration:.2f} seconds ({duration:.3f} milliseconds)")


# Run the async function
# asyncio.run(insert_data())

###使用向量搜尋功能

def vector_search(container, vectors, similarity_score=1.0, num_results=20):
    results = container.query_items(
        query='''
        SELECT TOP @num_results c.id, c.title, c.overview, VectorDistance(c.vector, @embedding) as SimilarityScore 
        FROM c
        ORDER BY VectorDistance(c.vector,@embedding)
        ''',
        parameters=[
            {"name": "@embedding", "value": vectors},
            {"name": "@num_results", "value": num_results},
            {"name": "@similarity_score", "value": similarity_score}
        ],
        enable_cross_partition_query=True,
        populate_query_metrics=True
    )
    results = list(results)
    formatted_results = [{'SimilarityScore': result.get('SimilarityScore', 0.0), 'document': result} for result in results]

    print("DEBUG] vector_search top results:")
    for result in formatted_results:
        print(result['document']['id'], result['document']['title'], result['SimilarityScore'])
    return formatted_results

###使用集合名稱查詢資料
def lookup_by_collection(container, collection_name: str, limit: int = 10):
    return list(container.query_items(
        query="""
        SELECT TOP @limit c.id, c.title, c.overview, c.belongs_to_collection, c.genres
        FROM c
        WHERE IS_DEFINED(c.belongs_to_collection)
          AND c.belongs_to_collection.name = @name
        """,
        parameters=[
            {"name": "@limit", "value": limit},
            {"name": "@name", "value": collection_name},
        ],
        enable_cross_partition_query=True,
    ))
    print("lookup_by_collection hits:", len(results))
    return results

###使用標題查詢資料
def lookup_by_title(container, title: str, limit: int = 10):
    return list(container.query_items(
        query="""
        SELECT TOP @limit c.id, c.title, c.overview, c.belongs_to_collection, c.genres
        FROM c
        WHERE IS_DEFINED(c.title)
          AND CONTAINS(LOWER(c.title), LOWER(@title))
        """,
        parameters=[
            {"name": "@limit", "value": limit},
            {"name": "@title", "value": title},
        ],
        enable_cross_partition_query=True
    ))


###使用聊天歷史功能
def get_chat_history(container, completions=3):
    results = container.query_items(
        query='''
        SELECT TOP @completions *
        FROM c
        ORDER BY c._ts DESC
        ''',
        parameters=[
            {"name": "@completions", "value": completions},
        ],
        enable_cross_partition_query=True
    )
    results = list(results)
    return results


###使用實體抽取功能
def extract_entities(user_input: str) -> dict:
    system = (
        "You extract structured entities from a movie question.\n"
        "Return ONLY valid JSON. No markdown, no extra text.\n"
        "If unsure, use null.\n"
        "Schema:\n"
        "{\n"
        '  "title": string|null,\n'
        '  "collection": string|null,\n'
        '  "genre": string|null,\n'
        '  "person": string|null,\n'
        '  "year": int|null\n'
        "}\n"
    )

    resp = openai_client.chat.completions.create(
        model=openai_completions_deployment,  
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_input},
        ],
        temperature=1
    )
    text = resp.model_dump()["choices"][0]["message"]["content"]
    return json.loads(text)


def generate_completion(user_prompt, vector_search_results, chat_history):
    system_prompt = '''
    You are an intelligent assistant for movies. You are designed to provide helpful answers to user questions about movies in your database.
    You are friendly, helpful, and informative and can be lighthearted. Be concise in your responses, but still friendly.
     - Only answer questions related to the information provided below. Provide at least 3 candidate movie answers in a list.
     - Write two lines of whitespace between each answer in the list.
    '''

    messages = [{'role': 'system', 'content': system_prompt}]
    for chat in chat_history:
        messages.append({'role': 'user', 'content': chat['prompt'] + " " + chat['completion']})
    messages.append({'role': 'user', 'content': user_prompt})
    for result in vector_search_results:
        messages.append({'role': 'system', 'content': json.dumps(result['document'])})

    response = openai_client.chat.completions.create(
        model=openai_completions_deployment,
        messages=messages,
        temperature=1
    )    
    return response.model_dump()


###使用聊天完成功能
def chat_completion(cache_container, movies_container, user_input):
    # 先做聊天歷史（你原本是後面做，也可以維持原樣）
    print("[DEBUG] user_input =", user_input)
    chat_history = get_chat_history(cache_container, 3)
    print("[DEBUG] chat_history_len =", len(chat_history))

    # (A) 解析 + 精準查詢
    try:
        entities = extract_entities(user_input) 
        print("[DEBUG] entities =", entities)
    except Exception as e:
        print("[DEBUG] extract_entities error:", e)
        entities = None

    structured_docs = []

    def merge_and_dedup(list1, list2):
        combined = list1 + list2  # 先接在一起
        seen_ids = set()
        result = []
        for doc in combined:
            doc_id = doc.get("id")
            if doc_id not in seen_ids:
                seen_ids.add(doc_id)
                result.append(doc)
        return result

    if entities:
        # 1. 先用 title 精準鎖電影
        if entities.get("title"):
            structured_docs = lookup_by_title(movies_container, entities["title"], limit=10)
        # 2. 再看有沒有 collection，可以補充同系列其他片
        if entities.get("collection"):
            collection_docs = lookup_by_collection(movies_container, entities["collection"], limit=10)
            # 合併去重
            structured_docs = merge_and_dedup(structured_docs, collection_docs)
            
    print("[DEBUG] structured_docs =", structured_docs)
    if structured_docs:
        print("[DEBUG] structured_docs =", structured_docs[0])
        # 把 structured_docs 轉成你 generate_completion 目前吃的格式
        # 你目前 generate_completion 期待 vector_search_results 是 list，每個元素有 result['document']
        structured_results = [{"document": doc, "SimilarityScore": 0.0} for doc in structured_docs]

        completions_results = generate_completion(user_input, structured_results, chat_history)
        cache_response(cache_container, user_input, generate_embeddings(user_input), completions_results)
        return completions_results["choices"][0]["message"]["content"], False
        print("entities:", entities)
        print("structured_docs count:", len(structured_docs))

    # (B) fallback：原本向量搜尋流程
    print("[DEBUG] fallback to vector search")
    user_embeddings = generate_embeddings(user_input)
    cache_results = get_cache(container=cache_container, vectors=user_embeddings, similarity_score=0.1, num_results=1)
    if len(cache_results) > 0:
        return cache_results[0]["completion"], True

    search_results = vector_search(movies_container, user_embeddings)

    TOP_K = 3        # 固定保留的前幾名
    RANDOM_K = 2     # 從後面隨機挑幾部
    # 1. 先按原本順序切出固定前幾名
    top_results = search_results[:TOP_K]
    # 2. 剩下的當「候選池」
    extra_pool = search_results[TOP_K:]
    # 3. 從候選池隨機抽幾部（數量要 <= 候選池長度）
    if len(extra_pool) > 0:
        k = min(RANDOM_K, len(extra_pool))
        extra_picks = random.sample(extra_pool, k=k)
    else:
        extra_picks = []
    # 4. 合併成最後要給 LLM 的清單
    mixed_results = top_results + extra_picks
    print("[DEBUG] top_results size =", len(top_results))
    print("[DEBUG] extra_pool size =", len(extra_pool))
    print("[DEBUG] extra_picks size =", len(extra_picks))
    # 你也可以印一下 title 看看
    for r in mixed_results:
        print("  -", r["document"].get("title"), "| score =", r["SimilarityScore"])

    print("DEBUG] search_results count:", len(mixed_results))
    completions_results = generate_completion(user_input, mixed_results, chat_history)
    cache_response(cache_container, user_input, user_embeddings, completions_results)
    return completions_results["choices"][0]["message"]["content"], False

###使用快取功能
def cache_response(container, user_prompt, prompt_vectors, response):
    chat_document = {
        'id': str(uuid.uuid4()),
        'prompt': user_prompt,
        'completion': response['choices'][0]['message']['content'],
        'completionTokens': str(response['usage']['completion_tokens']),
        'promptTokens': str(response['usage']['prompt_tokens']),
        'totalTokens': str(response['usage']['total_tokens']),
        'model': response['model'],
        'vector': prompt_vectors
    }
    container.create_item(body=chat_document)

###使用快取功能
def get_cache(container, vectors, similarity_score=0.1, num_results=3):
    # Execute the query
    results = container.query_items(
        query= '''
        SELECT TOP @num_results *
        FROM c
        WHERE VectorDistance(c.vector,@embedding) < @similarity_score
        ORDER BY VectorDistance(c.vector,@embedding)
        ''',
        parameters=[
            {"name": "@embedding", "value": vectors},
            {"name": "@num_results", "value": num_results},
            {"name": "@similarity_score", "value": similarity_score},
        ],
        enable_cross_partition_query=True, populate_query_metrics=True)
    results = list(results)
    return results

#使用 Gradio 建立聊天介面
chat_history = []

with gr.Blocks() as demo:
    chatbot = gr.Chatbot(label="Cosmic Movie Assistant")  #, type="tuples"
    msg = gr.Textbox(label="Ask me about movies in the Cosmic Movie Database!")
    clear = gr.Button("Clear")


    def user(user_message, chat_history):
        start_time = time.time()
        response_payload, cached = chat_completion(cache_container, movies_container, user_message)
        end_time = time.time()
        elapsed_time = round((end_time - start_time) * 1000, 2)
        details = f"\n (Time: {elapsed_time}ms)"
        if cached:
            details += " (Cached)"
        chat_history=chat_history+[{'role': 'user', 'content': user_message}, {'role': 'assistant', 'content': response_payload + details}]
        
        return gr.update(value=""), chat_history
    
    msg.submit(user, [msg, chatbot], [msg, chatbot], queue=False)
    clear.click(lambda: None, None, chatbot, queue=False)

# Launch the Gradio interface
demo.launch(debug=True, share=False)

# Be sure to run this cell to close or restart the Gradio demo
demo.close()