import { Component, ElementRef, EventEmitter, Input, Output, ViewChild } from '@angular/core';
import { Option, search, VALUE_OPERATORS, ValueOperator } from '../../models/policy-conditions';

/** Drop-down with search that takes several of the given options and nothing else; with the operator "is" only one. */
@Component({
  selector: 'edc-demo-option-picker',
  templateUrl: './option-picker.component.html',
  styleUrls: ['./option-picker.component.scss']
})
export class OptionPickerComponent {
  @Input({ required: true }) label = '';
  @Input({ required: true }) options: Option[] = [];
  @Input() placeholder = 'Any';
  @Input() hint = '';
  @Input() selected: string[] = [];
  @Output() selectedChange = new EventEmitter<string[]>();

  /** Shows the choice of the operator when set. */
  @Input() operator?: ValueOperator;
  @Output() operatorChange = new EventEmitter<ValueOperator>();
  readonly operators = VALUE_OPERATORS;

  @ViewChild('input') private input!: ElementRef<HTMLInputElement>;
  text = '';

  get matching(): Option[] {
    return search(this.options.filter(o => !this.selected.includes(o.value)), this.text);
  }

  labelOf(value: string): string {
    return this.options.find(o => o.value === value)?.label ?? value;
  }

  add(value: string): void {
    this.clearText();
    this.selectedChange.emit(this.operator === 'eq' ? [value] : [...this.selected, value]);
  }

  remove(value: string): void {
    this.selectedChange.emit(this.selected.filter(v => v !== value));
  }

  setOperator(operator: ValueOperator): void {
    this.operatorChange.emit(operator);
    if (operator === 'eq' && this.selected.length > 1) {
      this.selectedChange.emit(this.selected.slice(0, 1));
    }
  }

  /** Text that was not picked from the list means nothing, so it does not stay. */
  clearText(): void {
    this.text = '';
    this.input.nativeElement.value = '';
  }

  trackByValue(_: number, option: Option): string {
    return option.value;
  }
}
