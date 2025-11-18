# -*- coding: utf-8 -*-
"""
素材库管理
负责素材的存储、查询和管理
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

from ..models.generation_models import Asset, AssetType
from ..utils import get_logger

logger = get_logger(__name__)


class AssetLibrary:
    """素材库管理器"""
    
    def __init__(self, project_id: str, base_dir: str = "data/projects"):
        """
        初始化素材库
        
        Args:
            project_id: 项目ID
            base_dir: 项目根目录
        """
        self.project_id = project_id
        self.base_dir = Path(base_dir)
        self.project_dir = self.base_dir / project_id
        
        # 素材分类存储
        self.characters: Dict[str, List[Asset]] = {}   # 角色名 -> 素材列表
        self.items: Dict[str, List[Asset]] = {}       # 物品名 -> 素材列表
        self.scenes: Dict[str, List[Asset]] = {}      # 场景名 -> 素材列表
        self.compositions: List[Asset] = []           # 组合素材列表
        self.panels: List[Asset] = []                 # 最终分镜列表
        
        # 索引：asset_id -> Asset
        self._index: Dict[str, Asset] = {}
        
        # 初始化目录结构
        self._init_directories()
        
        # 加载已有素材
        self._load_assets()
        
        logger.info(f"素材库初始化完成: {project_id}")
    
    def _init_directories(self):
        """初始化目录结构"""
        dirs = [
            self.project_dir / "assets" / "characters",
            self.project_dir / "assets" / "items",
            self.project_dir / "assets" / "scenes",
            self.project_dir / "assets" / "compositions",
            self.project_dir / "assets" / "thumbs",
            self.project_dir / "panels",
            self.project_dir / "generated",
        ]
        for dir_path in dirs:
            dir_path.mkdir(parents=True, exist_ok=True)
    
    def _load_assets(self):
        """加载已有素材"""
        manifest_file = self.project_dir / "assets" / "manifest.json"
        
        if manifest_file.exists():
            try:
                with open(manifest_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # 恢复素材
                for asset_dict in data.get("assets", []):
                    # 转换ISO格式字符串为datetime（顶部已导入datetime）
                    if isinstance(asset_dict.get('created_at'), str):
                        asset_dict['created_at'] = datetime.fromisoformat(asset_dict['created_at'])
                    if isinstance(asset_dict.get('updated_at'), str):
                        asset_dict['updated_at'] = datetime.fromisoformat(asset_dict['updated_at'])
                    asset = Asset(**asset_dict)
                    self._add_to_index(asset)
                
                logger.info(f"已加载 {len(self._index)} 个素材")
            except Exception as e:
                logger.error(f"加载素材清单失败: {e}")
    
    def _asset_to_dict(self, asset: Asset) -> dict:
        """将Asset转换为可JSON序列化的dict"""
        # Pydantic v1/v2 兼容
        try:
            asset_dict = asset.dict()
        except AttributeError:
            asset_dict = asset.model_dump()
        
        # 转换datetime为ISO格式字符串
        if isinstance(asset_dict.get('created_at'), datetime):
            asset_dict['created_at'] = asset_dict['created_at'].isoformat()
        if isinstance(asset_dict.get('updated_at'), datetime):
            asset_dict['updated_at'] = asset_dict['updated_at'].isoformat()
        return asset_dict
    
    def _save_manifest(self):
        """保存素材清单"""
        manifest_file = self.project_dir / "assets" / "manifest.json"
        
        data = {
            "project_id": self.project_id,
            "updated_at": datetime.now().isoformat(),
            "total_assets": len(self._index),
            "assets": [self._asset_to_dict(asset) for asset in self._index.values()]
        }
        
        with open(manifest_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def add_asset(self, asset: Asset) -> Asset:
        """
        添加素材到库
        
        Args:
            asset: 素材对象
            
        Returns:
            添加的素材对象
        """
        self._add_to_index(asset)
        self._save_manifest()
        logger.info(f"素材已添加: {asset.asset_id} ({asset.asset_type}/{asset.name})")
        return asset
    
    def _add_to_index(self, asset: Asset):
        """添加到内部索引"""
        self._index[asset.asset_id] = asset
        
        # 按类型分类
        if asset.asset_type == AssetType.CHARACTER:
            self.characters.setdefault(asset.name, []).append(asset)
        elif asset.asset_type == AssetType.ITEM:
            self.items.setdefault(asset.name, []).append(asset)
        elif asset.asset_type == AssetType.SCENE:
            self.scenes.setdefault(asset.name, []).append(asset)
        elif asset.asset_type == AssetType.COMPOSITION:
            self.compositions.append(asset)
        elif asset.asset_type == AssetType.PANEL:
            self.panels.append(asset)
    
    def get_asset(self, asset_id: str) -> Optional[Asset]:
        """根据ID获取素材"""
        return self._index.get(asset_id)
    
    def find_character(self, name: str) -> Optional[Asset]:
        """查找角色素材（返回最新的）"""
        # 优先从Redis获取（队列模式）
        from backend.core.queue_manager import QueueManager
        from backend.utils.config_loader import config
        
        analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
        is_queue_mode = (analysis_mode == "queue")
        
        if is_queue_mode:
            asset_data = QueueManager.get_asset_image_path(
                project_id=self.project_id,
                element_type="character",
                element_name=name
            )
            if asset_data:
                # 尝试获取full_body变体（优先）
                from backend.core.queue_manager import redis_data_conn
                import json
                
                variant_key = f"project:{self.project_id}:asset:character:{name}:full_body"
                variant_data = redis_data_conn.get(variant_key)
                if variant_data:
                    variant_info = json.loads(variant_data)
                    image_path = variant_info.get("image_path", "")
                else:
                    # 如果没有full_body，使用主数据中的第一个变体
                    variants = asset_data.get("variants", {})
                    if variants:
                        first_variant = list(variants.values())[0]
                        image_path = first_variant.get("image_path", "")
                    else:
                        image_path = ""
                
                if image_path:
                    # 构建完整路径
                    full_path = self.project_dir / image_path
                    if full_path.exists():
                        # 创建Asset对象
                        from ..models.generation_models import Asset, AssetType
                        from datetime import datetime
                        asset = Asset(
                            asset_id=asset_data.get("asset_id", f"character_{name}"),
                            project_id=self.project_id,
                            asset_type=AssetType.CHARACTER,
                            name=name,
                            file_path=str(full_path),
                            description=asset_data.get("description", ""),
                            created_at=datetime.fromisoformat(asset_data.get("created_at", datetime.now().isoformat()))
                        )
                        return asset
        
        # 降级到文件系统查询（V2模式）
        assets = self.characters.get(name, [])
        if not assets:
            return None
        return sorted(assets, key=lambda a: a.created_at, reverse=True)[0]
    
    def find_item(self, name: str) -> Optional[Asset]:
        """查找物品素材（返回最新的）"""
        # 优先从Redis获取（队列模式）
        from backend.core.queue_manager import QueueManager
        from backend.utils.config_loader import config
        
        analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
        is_queue_mode = (analysis_mode == "queue")
        
        if is_queue_mode:
            asset_data = QueueManager.get_asset_image_path(
                project_id=self.project_id,
                element_type="item",
                element_name=name
            )
            if asset_data:
                # 尝试获取v1变体（优先）
                from backend.core.queue_manager import redis_data_conn
                import json
                
                variant_key = f"project:{self.project_id}:asset:item:{name}:v1"
                variant_data = redis_data_conn.get(variant_key)
                if variant_data:
                    variant_info = json.loads(variant_data)
                    image_path = variant_info.get("image_path", "")
                else:
                    # 如果没有v1，使用主数据中的第一个变体
                    variants = asset_data.get("variants", {})
                    if variants:
                        first_variant = list(variants.values())[0]
                        image_path = first_variant.get("image_path", "")
                    else:
                        image_path = ""
                
                if image_path:
                    # 构建完整路径
                    full_path = self.project_dir / image_path
                    if full_path.exists():
                        # 创建Asset对象
                        from ..models.generation_models import Asset, AssetType
                        from datetime import datetime
                        asset = Asset(
                            asset_id=asset_data.get("asset_id", f"item_{name}"),
                            project_id=self.project_id,
                            asset_type=AssetType.ITEM,
                            name=name,
                            file_path=str(full_path),
                            description=asset_data.get("description", ""),
                            created_at=datetime.fromisoformat(asset_data.get("created_at", datetime.now().isoformat()))
                        )
                        return asset
        
        # 降级到文件系统查询（V2模式）
        assets = self.items.get(name, [])
        if not assets:
            return None
        return sorted(assets, key=lambda a: a.created_at, reverse=True)[0]
    
    def find_scene(self, name: str) -> Optional[Asset]:
        """查找场景素材（返回最新的）"""
        # 优先从Redis获取（队列模式）
        from backend.core.queue_manager import QueueManager
        from backend.utils.config_loader import config
        
        analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
        is_queue_mode = (analysis_mode == "queue")
        
        if is_queue_mode:
            asset_data = QueueManager.get_asset_image_path(
                project_id=self.project_id,
                element_type="scene",
                element_name=name
            )
            if asset_data:
                # 尝试获取v1变体（优先）
                from backend.core.queue_manager import redis_data_conn
                import json
                
                variant_key = f"project:{self.project_id}:asset:scene:{name}:v1"
                variant_data = redis_data_conn.get(variant_key)
                if variant_data:
                    variant_info = json.loads(variant_data)
                    image_path = variant_info.get("image_path", "")
                else:
                    # 如果没有v1，使用主数据中的第一个变体
                    variants = asset_data.get("variants", {})
                    if variants:
                        first_variant = list(variants.values())[0]
                        image_path = first_variant.get("image_path", "")
                    else:
                        image_path = ""
                
                if image_path:
                    # 构建完整路径
                    full_path = self.project_dir / image_path
                    if full_path.exists():
                        # 创建Asset对象
                        from ..models.generation_models import Asset, AssetType
                        from datetime import datetime
                        asset = Asset(
                            asset_id=asset_data.get("asset_id", f"scene_{name}"),
                            project_id=self.project_id,
                            asset_type=AssetType.SCENE,
                            name=name,
                            file_path=str(full_path),
                            description=asset_data.get("description", ""),
                            created_at=datetime.fromisoformat(asset_data.get("created_at", datetime.now().isoformat()))
                        )
                        return asset
        
        # 降级到文件系统查询（V2模式）
        assets = self.scenes.get(name, [])
        if not assets:
            return None
        return sorted(assets, key=lambda a: a.created_at, reverse=True)[0]
    
    def list_assets(
        self,
        asset_type: Optional[AssetType] = None,
        name: Optional[str] = None
    ) -> List[Asset]:
        """列出素材"""
        assets = list(self._index.values())
        if asset_type:
            assets = [a for a in assets if a.asset_type == asset_type]
        if name:
            assets = [a for a in assets if a.name == name]
        return assets
    
    def search_assets(self, query: str) -> List[Asset]:
        """搜索素材（名称或描述）"""
        query_lower = query.lower()
        results = []
        for asset in self._index.values():
            if (query_lower in asset.name.lower() or 
                query_lower in asset.description.lower()):
                results.append(asset)
        return results
    
    def delete_asset(self, asset_id: str) -> bool:
        """删除素材"""
        asset = self._index.get(asset_id)
        if not asset:
            return False
        
        # 从索引移除
        del self._index[asset_id]
        
        # 从分类移除
        if asset.asset_type == AssetType.CHARACTER:
            if asset.name in self.characters:
                self.characters[asset.name] = [
                    a for a in self.characters[asset.name] 
                    if a.asset_id != asset_id
                ]
                if not self.characters[asset.name]:
                    del self.characters[asset.name]
        
        elif asset.asset_type == AssetType.ITEM:
            if asset.name in self.items:
                self.items[asset.name] = [
                    a for a in self.items[asset.name]
                    if a.asset_id != asset_id
                ]
                if not self.items[asset.name]:
                    del self.items[asset.name]
        
        elif asset.asset_type == AssetType.SCENE:
            if asset.name in self.scenes:
                self.scenes[asset.name] = [
                    a for a in self.scenes[asset.name]
                    if a.asset_id != asset_id
                ]
                if not self.scenes[asset.name]:
                    del self.scenes[asset.name]
        
        elif asset.asset_type == AssetType.COMPOSITION:
            self.compositions = [
                a for a in self.compositions
                if a.asset_id != asset_id
            ]
        
        elif asset.asset_type == AssetType.PANEL:
            self.panels = [
                a for a in self.panels
                if a.asset_id != asset_id
            ]
        
        # 删除文件
        file_path = Path(asset.file_path)
        if file_path.exists():
            file_path.unlink()
        
        # 保存清单
        self._save_manifest()
        
        logger.info(f"素材已删除: {asset_id}")
        return True
    
    @property
    def total_assets(self) -> int:
        """素材总数"""
        return len(self._index)
    
    @property
    def stats(self) -> Dict[str, int]:
        """统计信息"""
        return {
            "total": self.total_assets,
            "characters": sum(len(v) for v in self.characters.values()),
            "items": sum(len(v) for v in self.items.values()),
            "scenes": sum(len(v) for v in self.scenes.values()),
            "compositions": len(self.compositions),
            "panels": len(self.panels)
        }