import json
import asyncio
from pathlib import Path
from mongodb_client import MongoDBClient


async def upload_file(client: MongoDBClient, collection_name: str, file_path: Path):
    with open(file_path, 'r', encoding='utf-8') as f:
        documents = json.load(f)

    for doc in documents:
        doc.pop('_id', None)

    collection = client.db[collection_name]

    if documents:
        result = await collection.insert_many(documents)
        print(f"Inserted {len(result.inserted_ids)} documents into {collection_name}")
    else:
        print(f"No documents in {file_path.name}")


async def main():
    client = MongoDBClient("mongodb://localhost:27017", db_name="echolalia_db")

    try:
        data_dir = Path(__file__).parent.parent.parent / 'resources' / 'data' / 'db'

        for file_path in data_dir.iterdir():
            if file_path.is_file() and file_path.suffix == '.json':
                parts = file_path.stem.split('.')
                if len(parts) >= 2:
                    collection_name = parts[-1]
                    await upload_file(client, collection_name, file_path)
    finally:
        if hasattr(client, 'close'):
            client.close()


if __name__ == "__main__":
    asyncio.run(main())