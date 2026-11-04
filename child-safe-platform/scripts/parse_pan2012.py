"""
Stream-parser for PAN-2012 Sexual Predator Identification Corpus.
Uses iterparse for fast, memory-efficient streaming of the 375MB XML file.
Extracts labeled (text, GROOMING) and (text, SAFE) samples into data/pan2012_extracted.json.
"""

import os
import json
import xml.etree.ElementTree as ET
from html import unescape

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAN_DIR = os.path.join(BASE_DIR, 'data', 'pan2')
XML_FILE = os.path.join(PAN_DIR, 'pan12-sexual-predator-identification-test-corpus-2012-05-17.xml')
GROUND_TRUTH = os.path.join(PAN_DIR, 'pan12-sexual-predator-identification-groundtruth-problem2.txt')
OUTPUT_FILE = os.path.join(BASE_DIR, 'data', 'pan2012_extracted.json')


def load_ground_truth(filepath: str) -> set:
    """Load set of (conversation_id, line_id) that are suspicious/grooming."""
    suspicious_pairs = set()
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            parts = line.strip().split('\t')
            if len(parts) >= 2:
                conv_id = parts[0].strip()
                line_id = parts[1].strip()
                suspicious_pairs.add((conv_id, line_id))
    print(f"Loaded {len(suspicious_pairs)} labeled predatory lines from ground truth.")
    return suspicious_pairs


def parse_and_extract(max_grooming: int = 3000, max_safe: int = 3000):
    """
    Stream-parse the XML file and extract balanced grooming and safe samples.
    """
    if not os.path.exists(XML_FILE):
        print(f"Error: XML file not found at {XML_FILE}")
        return
    if not os.path.exists(GROUND_TRUTH):
        print(f"Error: Ground truth file not found at {GROUND_TRUTH}")
        return

    suspicious_pairs = load_ground_truth(GROUND_TRUTH)

    grooming_samples = []
    safe_samples = []

    print("Streaming XML file with iterparse (memory-efficient)...")
    context = ET.iterparse(XML_FILE, events=('end',))
    
    current_conv_id = None
    count = 0

    for event, elem in context:
        if elem.tag == 'conversation':
            current_conv_id = elem.attrib.get('id')
            # Extract messages
            for msg in elem.findall('message'):
                line_num = msg.attrib.get('line')
                text_elem = msg.find('text')
                if text_elem is not None and text_elem.text:
                    raw_text = unescape(text_elem.text.strip())
                    
                    # Filter out empty or trivially short non-informative strings
                    if len(raw_text) < 4 or raw_text.startswith('http') or raw_text.startswith('bugmail:'):
                        continue

                    is_suspicious = (current_conv_id, str(line_num)) in suspicious_pairs

                    if is_suspicious:
                        if len(grooming_samples) < max_grooming:
                            grooming_samples.append({
                                'text': raw_text,
                                'category': 'GROOMING'
                            })
                    else:
                        # Collect safe samples with length/quality check
                        if len(safe_samples) < max_safe and len(raw_text) > 10:
                            safe_samples.append({
                                'text': raw_text,
                                'category': 'SAFE'
                            })

            # Clear element from memory to keep RAM usage low
            elem.clear()
            count += 1
            if count % 20000 == 0:
                print(f"  Processed {count} conversations | Grooming: {len(grooming_samples)} | Safe: {len(safe_samples)}")

            # Stop once we have gathered sufficient balanced samples
            if len(grooming_samples) >= max_grooming and len(safe_samples) >= max_safe:
                print("Target quota reached! Finalizing extraction...")
                break

    extracted_dataset = grooming_samples + safe_samples
    print(f"\nExtraction Complete!")
    print(f"  GROOMING samples: {len(grooming_samples)}")
    print(f"  SAFE samples:     {len(safe_samples)}")
    print(f"  Total extracted:  {len(extracted_dataset)}")

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(extracted_dataset, f, indent=2, ensure_ascii=False)

    print(f"Saved extracted dataset to: {OUTPUT_FILE}")


if __name__ == '__main__':
    parse_and_extract(max_grooming=3000, max_safe=3000)
