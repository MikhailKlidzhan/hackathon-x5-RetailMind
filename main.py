import re
import os
import time
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Глобальные переменные для модели
ner_pipeline = None
model_loaded = False

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом модели"""
    global ner_pipeline, model_loaded
    
    try:
        logger.info("Загрузка модели...")
        
        # Путь к модели - используем относительный путь
        model_name = os.getenv("MODEL_PATH", "./ner-model/cointegrated_rubert_tiny2")
        
        # Проверяем существование модели
        if not os.path.exists(model_name):
            raise FileNotFoundError(f"Модель не найдена по пути: {model_name}")
        
        logger.info(f"Загрузка модели из: {model_name}")
        
        # Загрузка модели с таймаутом
        tokenizer = await asyncio.wait_for(
            asyncio.to_thread(AutoTokenizer.from_pretrained, model_name),
            timeout=30.0
        )
        
        model = await asyncio.wait_for(
            asyncio.to_thread(AutoModelForTokenClassification.from_pretrained, model_name),
            timeout=30.0
        )
        
        ner_pipeline = await asyncio.wait_for(
            asyncio.to_thread(
                pipeline,
                "ner",
                model=model,
                tokenizer=tokenizer,
                aggregation_strategy=None
            ),
            timeout=10.0
        )
        
        model_loaded = True
        logger.info("✅ Модель успешно загружена")
        
    except asyncio.TimeoutError:
        logger.error("Таймаут загрузки модели")
        model_loaded = False
    except Exception as e:
        logger.error(f"❌ Ошибка загрузки модели: {e}")
        model_loaded = False
    
    yield
    
    logger.info("Остановка сервиса")

app = FastAPI(
    title="X5 NER API",
    description="API для извлечения сущностей из поисковых запросов",
    version="1.0.0",
    lifespan=lifespan
)

class PredictIn(BaseModel):
    input: str

class SpanOut(BaseModel):
    start_index: int
    end_index: int
    entity: str

@app.get("/health")
async def health():
    """Health check с проверкой состояния модели"""
    return {
        "status": "ok" if model_loaded else "error",
        "model_loaded": model_loaded,
        "timestamp": time.time()
    }

@app.post("/api/predict", response_model=List[SpanOut])
async def predict(payload: PredictIn) -> List[SpanOut]:
    """
    Основной endpoint для предсказания сущностей
    Требование: время ответа < 1 секунды
    """
    start_time = time.time()
    text = payload.input.strip()
    
    # Проверка на пустой вход согласно ТЗ
    if not text:
        return []
    
    # Проверка загрузки модели
    if not model_loaded or ner_pipeline is None:
        raise HTTPException(status_code=503, detail="Модель не загружена")
    
    try:
        # Жесткий таймаут 0.9 секунды с запасом
        predictions = await asyncio.wait_for(
            asyncio.to_thread(ner_pipeline, text),
            timeout=0.9
        )
        
        # Сортировка предсказаний
        predictions = sorted(predictions, key=lambda x: x["start"])
        
        # Разбиваем текст на слова
        words = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", text)]
        spans: List[SpanOut] = []
        
        prev_entity_type = None
        for w_start, w_end, word in words:
            # Находим токены, принадлежащие текущему слову
            tokens_in_word = [t for t in predictions if t["start"] >= w_start and t["end"] <= w_end]
            
            if not tokens_in_word:
                # Пропускаем слова без сущностей
                prev_entity_type = None
                continue
            
            # Берем первую сущность в слове
            first_entity = tokens_in_word[0]["entity"]
            
            # Извлекаем базовый тип сущности (без B-/I- префикса)
            base_entity = first_entity[2:] if first_entity.startswith(("B-", "I-")) else first_entity
            
            # Определяем BIO-префикс
            if prev_entity_type == base_entity:
                bio_label = f"I-{base_entity}"
            else:
                bio_label = f"B-{base_entity}"
                prev_entity_type = base_entity
            
            spans.append(SpanOut(
                start_index=w_start, 
                end_index=w_end, 
                entity=bio_label
            ))
        
        duration = time.time() - start_time
        logger.info(f"✅ Запрос: '{text}' -> {len(spans)} сущностей за {duration:.3f}с")
        
        # Логируем медленные запросы
        if duration > 0.5:
            logger.warning(f"⚠️ Медленный запрос: {duration:.3f}с")
        
        return spans
        
    except asyncio.TimeoutError:
        logger.warning(f"⏰ Таймаут предсказания для: '{text}'")
        return []  # Согласно ТЗ - возвращаем пустой список при таймауте
        
    except Exception as e:
        logger.error(f"❌ Ошибка предсказания для '{text}': {e}")
        raise HTTPException(status_code=500, detail=f"Ошибка предсказания: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        workers=1,
        log_level="info"
    )