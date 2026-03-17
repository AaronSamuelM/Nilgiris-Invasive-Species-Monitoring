import os
import shutil
import yaml
from pathlib import Path
from sklearn.model_selection import train_test_split
import cv2
import numpy as np
class DatasetPreparator:
    def __init__(self, source_dir: str, output_dir: str):
        self.source_dir = Path(source_dir)
        self.output_dir = Path(output_dir)
        self.classes = ['Cestrum']
        self.class_to_idx = {cls: idx for idx, cls in enumerate(self.classes)}
    def create_directory_structure(self):
        for split in ['train', 'val', 'test']:
            (self.output_dir / split / 'images').mkdir(parents=True, exist_ok=True)
            (self.output_dir / split / 'labels').mkdir(parents=True, exist_ok=True)
        print("✓ Directory structure created")
    def process_images(self, train_split=0.7, val_split=0.15):
        all_images = []
        for class_name in self.classes:
            class_dir = self.source_dir / class_name
            if not class_dir.exists():
                print(f"Warning: {class_name} directory not found")
                continue
            for ext in ['*.jpg', '*.jpeg', '*.png', '*.JPG', '*.JPEG', '*.PNG','*.jfif','*.JFIF']:
                images = list(class_dir.rglob(ext))
                all_images.extend([(img, class_name) for img in images])
        print(f"Found {len(all_images)} images across {len(self.classes)} classes")
        train_val, test = train_test_split(all_images, test_size=1-train_split-val_split, random_state=42)
        train, val = train_test_split(train_val, test_size=val_split/(train_split+val_split), random_state=42)
        for split_name, split_data in [('train', train), ('val', val), ('test', test)]:
            self._process_split(split_name, split_data)
        
        print(f"✓ Dataset split: Train={len(train)}, Val={len(val)}, Test={len(test)}")
    def _process_split(self, split_name: str, images_list: list):
        for idx, (img_path, class_name) in enumerate(images_list):
            try:
                img = cv2.imread(str(img_path))
                if img is None:
                    continue
                h, w = img.shape[:2]
                new_img_name = f"{split_name}_{class_name}_{idx}.jpg"
                dest_img = self.output_dir / split_name / 'images' / new_img_name
                cv2.imwrite(str(dest_img), img)
                class_id = self.class_to_idx[class_name]
                label_content = f"{class_id} 0.5 0.5 1.0 1.0\n"
                label_path = self.output_dir / split_name / 'labels' / f"{new_img_name.rsplit('.', 1)[0]}.txt"
                with open(label_path, 'w') as f:
                    f.write(label_content)      
            except Exception as e:
                print(f"Error processing {img_path}: {e}")
    def create_yaml_config(self):
        config = {
            'path': str(self.output_dir.absolute()),
            'train': 'train/images',
            'val': 'val/images',
            'test': 'test/images',
            'nc': len(self.classes),
            'names': self.classes
        }
        yaml_path = self.output_dir / 'data.yaml'
        with open(yaml_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        print(f"✓ YAML config created: {yaml_path}")
        return yaml_path
    def augment_dataset(self):
        """Apply data augmentation to training set"""
        import albumentations as A
        transform = A.Compose([
            A.HorizontalFlip(p=0.5),
            A.RandomBrightnessContrast(p=0.3),
            A.Rotate(limit=15, p=0.3),
            A.GaussNoise(p=0.2),
        ])
        train_img_dir = self.output_dir / 'train' / 'images'
        train_label_dir = self.output_dir / 'train' / 'labels'
        images = list(train_img_dir.glob('*.jpg'))
        print(f"Augmenting {len(images)} training images...")
        for img_path in images:
            img = cv2.imread(str(img_path))
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            augmented = transform(image=img)
            aug_img = cv2.cvtColor(augmented['image'], cv2.COLOR_RGB2BGR)
            aug_img_name = img_path.stem + '_aug' + img_path.suffix
            aug_img_path = train_img_dir / aug_img_name
            cv2.imwrite(str(aug_img_path), aug_img)
            label_path = train_label_dir / (img_path.stem + '.txt')
            if label_path.exists():
                aug_label_path = train_label_dir / (aug_img_name.rsplit('.', 1)[0] + '.txt')
                shutil.copy(label_path, aug_label_path)
        print("✓ Data augmentation completed")
def prepare_dataset(source_dir: str, output_dir: str = './data/weed_dataset'):
    preparator = DatasetPreparator(source_dir, output_dir)
    preparator.create_directory_structure()
    preparator.process_images()
    yaml_path = preparator.create_yaml_config()
    preparator.augment_dataset()   
    return yaml_path
if __name__ == '__main__':
    SOURCE_DIR = '../MH-Weed16'
    OUTPUT_DIR = '../data/weed_dataset'
    yaml_config = prepare_dataset(SOURCE_DIR, OUTPUT_DIR)
    print(f"\n✓ Dataset preparation complete!")
    print(f"YAML config: {yaml_config}")
