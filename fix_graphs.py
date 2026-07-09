import sys

def process_file(filepath):
    with open(filepath, 'r') as f:
        content = f.read()

    # Just search for "def test_" and wrap the function body in async with get_checkpoint_saver
    # Actually, it's easier to just use string replace.
    
    replacements = [
        ("tool = ReadApplicationMemoryTool(self.factory)\n        app = create_read_memory_graph(tool)\n        runner = WorkflowRunner(app)",
         "from app.graphs.checkpointing import get_checkpoint_saver\n        tool = ReadApplicationMemoryTool(self.factory)\n        async with get_checkpoint_saver() as checkpointer:\n            app = create_read_memory_graph(tool, checkpointer=checkpointer)\n            runner = WorkflowRunner(app)"),
        ("tool = ReminderActionTool(self.factory)\n        app = create_reminder_action_graph(tool)\n        runner = WorkflowRunner(app)",
         "from app.graphs.checkpointing import get_checkpoint_saver\n        tool = ReminderActionTool(self.factory)\n        async with get_checkpoint_saver() as checkpointer:\n            app = create_reminder_action_graph(tool, checkpointer=checkpointer)\n            runner = WorkflowRunner(app)")
    ]

    for old, new in replacements:
        content = content.replace(old, new)
        
    # Now we need to indent everything that comes after `runner = WorkflowRunner(app)`
    # This is tricky without a proper parser, let's just do it in vim or manually via multi_replace
    pass
