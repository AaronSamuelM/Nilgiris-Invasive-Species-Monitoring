from ultralytics import YOLO
import torch
from pathlib import Path
import yaml
class WeedDetectionTrainer:  
    def __init__(self, data_yaml: str, model_size: str = 'n'):
        self.data_yaml = data_yaml
        self.model_size = model_size
        self.model = None       
    def train(self, 
              epochs: int = 100,
              imgsz: int = 640,
              batch_size: int = 16,
              device: str = 'cuda' if torch.cuda.is_available() else 'cpu',
              project: str = 'runs/detect',
              name: str = 'weed_detector'):
        print(f"Training YOLOv8{self.model_size} on {device}")
        print(f"Dataset: {self.data_yaml}")
        self.model = YOLO(f'yolov8{self.model_size}.pt')
        results = self.model.train(
            data=self.data_yaml,
            epochs=epochs,
            imgsz=imgsz,
            batch=batch_size,
            device=device,
            project=project,
            name=name,
            patience=20,
            save=True,
            save_period=10,
            amp=True,
            augment=True,
            hsv_h=0.015,
            hsv_s=0.7,
            hsv_v=0.4,
            degrees=10.0,
            translate=0.1,
            scale=0.5,
            mosaic=1.0,
            mixup=0.0,
        )       
        print(f"✓ Training completed")
        return results   
    def export_for_deployment(self, 
                             format: str = 'onnx',
                             output_dir: str = './models'):
        if self.model is None:
            raise ValueError("Model not trained yet!")       
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        export_path = self.model.export(
            format=format,
            imgsz=640,
            optimize=True,
            half=False,
        )       
        print(f"✓ Model exported to: {export_path}")
        return export_path   
    def validate(self):
        if self.model is None:
            raise ValueError("Model not trained yet!")       
        metrics = self.model.val()      
        print("\n=== Validation Metrics ===")
        print(f"mAP50: {metrics.box.map50:.4f}")
        print(f"mAP50-95: {metrics.box.map:.4f}")
        print(f"Precision: {metrics.box.mp:.4f}")
        print(f"Recall: {metrics.box.mr:.4f}")       
        return metrics  
    def test_inference_speed(self, test_image: str):
        import time       
        if self.model is None:
            raise ValueError("Model not trained yet!")       
        for _ in range(10):
            _ = self.model(test_image, verbose=False)      
        times = []
        for _ in range(100):
            start = time.time()
            _ = self.model(test_image, verbose=False)
            times.append(time.time() - start)      
        avg_time = sum(times) / len(times)
        fps = 1 / avg_time     
        print(f"\n=== Inference Speed ===")
        print(f"Average time: {avg_time*1000:.2f} ms")
        print(f"FPS: {fps:.2f}")        
        return avg_time, fps   
    def load_trained_model(self, weights_path: str):
        self.model = YOLO(weights_path)
        print(f"✓ Model loaded from {weights_path}")
def train_weed_detector(
    data_yaml: str = '../data/weed_dataset/data.yaml',
    model_size: str = 'n',
    epochs: int = 100,
    batch_size: int = 16
):
    trainer = WeedDetectionTrainer(data_yaml, model_size)
    results = trainer.train(
        epochs=epochs,
        batch_size=batch_size,
        name=f'weed_yolo{model_size}'
    )
    metrics = trainer.validate()
    onnx_path = trainer.export_for_deployment(format='onnx', output_dir='./models')
    pt_path = trainer.model.export(format='torchscript', imgsz=640)
    test_img = Path(data_yaml).parent / 'test' / 'images'
    test_imgs = list(test_img.glob('*.jpg'))
    if test_imgs:
        trainer.test_inference_speed(str(test_imgs[0]))    
    print("\n=== Training Summary ===")
    print(f"Model: YOLOv8{model_size}")
    print(f"Best weights: {trainer.model.ckpt_path}")
    print(f"ONNX export: {onnx_path}")
    print(f"TorchScript export: {pt_path}")   
    return trainer, results
if __name__ == '__main__':
    trainer, results = train_weed_detector(
        data_yaml='../data/weed_dataset/data.yaml',
        model_size='n',
        epochs=100,
        batch_size=16
    )
    print("\n✓ Model ready for deployment!")