"""
Database module for Echolalia, containing MongoDB handler and data models.
"""

from echolalia.db.mongodb_client import MongoDBClient
from echolalia.db.models.user import UserModel

__all__ = ['MongoDBClient', 'UserModel']