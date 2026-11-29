from typing import Optional, Dict, Any, List
from app.core.config import settings


class MekoContextService:
    """Service for integrating Meko contextual memory layer."""
    
    def __init__(self):
        self.enabled = settings.MEKO_ENABLED and bool(settings.MEKO_API_KEY)
        self.mcp_url = settings.MEKO_MCP_URL
        self.api_key = settings.MEKO_API_KEY
        self.datapack_id = settings.MEKO_DATAPACK_ID
        
        if not self.enabled:
            print("Meko context service disabled. Configure MEKO_API_KEY to enable.")
    
    async def context_search(
        self,
        query: str,
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search Meko for relevant context, memories, and past conversations.
        
        Args:
            query: Search query
            user_id: Optional user ID for user-scoped search
        
        Returns:
            List of relevant context items
        """
        if not self.enabled:
            return []
        
        try:
            # TODO: Implement actual MCP client call to context_search
            # This requires MCP client library integration
            # For now, return empty list as placeholder
            return []
        except Exception as e:
            print(f"Error searching Meko context: {e}")
            return []
    
    async def save_conversation_memory(
        self,
        user_id: str,
        conversation_data: Dict[str, Any],
        memory_type: str = "conversation"
    ) -> bool:
        """
        Save conversation context to Meko memory.
        
        Only saves non-sensitive information with explicit consent.
        
        Args:
            user_id: User identifier
            conversation_data: Conversation data to store
            memory_type: Type of memory (conversation, preference, etc.)
        
        Returns:
            Success status
        """
        if not self.enabled:
            return False
        
        try:
            # Filter out sensitive medical information
            filtered_data = self._filter_sensitive_data(conversation_data)
            
            if not filtered_data:
                return False
            
            # TODO: Implement actual MCP client call to memory_save
            return True
        except Exception as e:
            print(f"Error saving conversation memory: {e}")
            return False
    
    async def retrieve_conversation_history(
        self,
        user_id: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Retrieve conversation history for a user.
        
        Args:
            user_id: User identifier
            limit: Maximum number of conversations to retrieve
        
        Returns:
            List of conversation history
        """
        if not self.enabled:
            return []
        
        try:
            # TODO: Implement actual MCP client call to conversation_retrieve
            return []
        except Exception as e:
            print(f"Error retrieving conversation history: {e}")
            return []
    
    async def save_user_preference(
        self,
        user_id: str,
        preference_key: str,
        preference_value: Any
    ) -> bool:
        """
        Save user preference (non-sensitive).
        
        Args:
            user_id: User identifier
            preference_key: Preference key (e.g., "language", "voice_speed")
            preference_value: Preference value
        
        Returns:
            Success status
        """
        if not self.enabled:
            return False
        
        try:
            # TODO: Implement actual MCP client call to memory_save
            return True
        except Exception as e:
            print(f"Error saving user preference: {e}")
            return False
    
    async def retrieve_user_preferences(
        self,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Retrieve user preferences.
        
        Args:
            user_id: User identifier
        
        Returns:
            Dictionary of user preferences
        """
        if not self.enabled:
            return {}
        
        try:
            # TODO: Implement actual MCP client call to memory_retrieve
            return {}
        except Exception as e:
            print(f"Error retrieving user preferences: {e}")
            return {}
    
    def _filter_sensitive_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Filter out sensitive medical information before saving to persistent memory.
        
        Sensitive data that should NOT be stored:
        - Medical diagnoses
        - Health history
        - Age
        - Personal symptoms
        - Prescription details
        
        Non-sensitive data that CAN be stored:
        - Preferred language
        - Current medicine being discussed (session context)
        - Selected pharmacy (session context)
        - Interaction preferences (with explicit consent)
        """
        sensitive_keys = [
            'diagnosis', 'health_history', 'age', 'symptoms',
            'medical_condition', 'prescription', 'allergies'
        ]
        
        filtered = {}
        for key, value in data.items():
            if key.lower() not in sensitive_keys:
                filtered[key] = value
        
        return filtered
    
    async def get_session_context(
        self,
        session_id: str
    ) -> Dict[str, Any]:
        """
        Get session-scoped context (stored in-memory, not persistent).
        
        This is used for sensitive conversation state that should not
        be written to persistent memory.
        
        Args:
            session_id: Session identifier
        
        Returns:
            Session context dictionary
        """
        # Session context is stored in-memory (e.g., Redis or dict)
        # This is a placeholder - implement with actual session storage
        return {}
    
    async def set_session_context(
        self,
        session_id: str,
        context: Dict[str, Any]
    ) -> bool:
        """
        Set session-scoped context.
        
        Args:
            session_id: Session identifier
            context: Context data to store
        
        Returns:
            Success status
        """
        # Session context is stored in-memory
        # This is a placeholder - implement with actual session storage
        return True
